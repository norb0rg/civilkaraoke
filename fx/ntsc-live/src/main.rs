//! ntsc-live: applies the ntsc-rs analog TV / VHS effect to a live video stream.
//!
//! Reads raw RGB24 frames (width x height x 3 bytes each) from stdin, applies the effect,
//! and writes the frames to stdout. ffmpeg does the decoding and encoding on either side,
//! see ../ntsc_look.sh.
//!
//! Usage: ntsc-live <width> <height> [preset.json]
//!        ntsc-live --print-default-preset > presets/my.json
//!   preset.json is a preset saved from the ntsc-rs app (or the web version at web.ntsc.rs).
//!   Without one, ntsc-rs's default settings are used.
//! Every 150 frames it prints to stderr the frame rate it delivers, and the frame rate it could
//! manage from its own processing time alone ("could do"); the second must stay above the first.

use std::io::{self, Read, Write};
use std::time::{Duration, Instant};

use ntsc_rs::settings::SettingsList;
use ntsc_rs::yiq_fielding::{BlitInfo, DeinterlaceMode, Rgb, YiqView, pixel_bytes_for};
use ntsc_rs::{Context, NtscEffect};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.get(1).map(String::as_str) == Some("--print-default-preset") {
        // A starting point for your own presets: ntsc-live --print-default-preset > my.json
        let json = SettingsList::<NtscEffect>::new()
            .to_json_string(&NtscEffect::default())
            .expect("can't write default preset");
        println!("{json}");
        return;
    }
    if args.len() < 3 {
        eprintln!("usage: ntsc-live <width> <height> [preset.json]");
        std::process::exit(2);
    }
    let width: usize = args[1].parse().expect("width must be a number");
    let height: usize = args[2].parse().expect("height must be a number");

    let effect = match args.get(3) {
        Some(path) => {
            let json = std::fs::read_to_string(path)
                .unwrap_or_else(|e| panic!("can't read preset {path}: {e}"));
            let effect = SettingsList::<NtscEffect>::new()
                .from_json(&json)
                .unwrap_or_else(|e| panic!("can't parse preset {path}: {e}"));
            eprintln!("ntsc-live: using preset {path}");
            effect
        }
        None => {
            eprintln!("ntsc-live: using ntsc-rs default settings");
            NtscEffect::default()
        }
    };

    let ctx = Context::new();
    let row_bytes = width * pixel_bytes_for::<Rgb, u8>();
    let frame_bytes = row_bytes * height;
    let blit = BlitInfo::from_full_frame(width, height, row_bytes);

    let mut input = vec![0u8; frame_bytes];
    let mut output = vec![0u8; frame_bytes];
    // Scratch buffer for the YIQ image, sized for the biggest field mode so it can be reused every frame.
    let mut scratch = vec![
        0f32;
        YiqView::buf_length_for((width, height), ntsc_rs::yiq_fielding::YiqField::Both)
    ];

    let mut stdin = io::stdin().lock();
    let mut stdout = io::stdout().lock();
    let mut frame_num: usize = 0;
    let mut busy = Duration::ZERO;
    let mut window_start = Instant::now();

    loop {
        // End of input (ffmpeg stopped) ends the program quietly.
        if stdin.read_exact(&mut input).is_err() {
            break;
        }
        let start = Instant::now();

        let field = effect.use_field.to_yiq_field(frame_num);
        let len = YiqView::buf_length_for((width, height), field);
        let mut yiq = YiqView::from_parts(&mut scratch[..len], (width, height), field);
        yiq.set_from_strided_buffer::<Rgb, u8, _>(&ctx, &input, blit, ());
        effect.apply_effect_to_yiq(&ctx, &mut yiq, frame_num, [1.0, 1.0]);
        yiq.write_to_strided_buffer::<Rgb, u8, _>(&ctx, &mut output, blit, DeinterlaceMode::Bob, ());

        busy += start.elapsed();
        // The reader on the other side (ffmpeg) going away also ends the program quietly.
        // Flush every frame: a caller that waits for each frame before sending the next would hang otherwise.
        if stdout.write_all(&output).and_then(|_| stdout.flush()).is_err() {
            break;
        }
        frame_num += 1;
        if frame_num % 150 == 0 {
            let fps = 150.0 / window_start.elapsed().as_secs_f64();
            let could = 150.0 / busy.as_secs_f64().max(1e-9);
            eprintln!("ntsc-live: {fps:.1} fps (could do {could:.0} fps)");
            busy = Duration::ZERO;
            window_start = Instant::now();
        }
    }
}
