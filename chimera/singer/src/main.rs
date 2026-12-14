//! Lets Chimera sing one of our songs: exact notes and times in, a WAV out.
//!   singer <job.json> <out.wav> <moves.tele> | singer <job.json> - --words      --words only prints how each word is pronounced
//! The .tele file holds how the mouth and throat moved, in Chimera's own format (chimera-cli's TeleRecorder), for the moving head.
//! The job is written by ~/karaoke/sing.py. Times are seconds from bar 1.

use chimera::anatomy::human::{ArticKey, ArticPatch, BODY_CHILD, BODY_FEMALE, BODY_MALE};
use chimera::phonetics::english::EnglishG2P;
use chimera::phonetics::sing::{SongOptions, SungNote, midi_to_hz, plan_song};
use chimera::phonetics::syllables::{SyllableParts, is_english_onset, syllabify_segments};
use chimera::phonetics::{Segment, Syllable};
use chimera::voice::human_voice::{HumanVoice, SourcePatch, VoiceTelemetry};
use serde::Deserialize;
use std::io::{Read, Write};

const FS: f64 = 48000.0;
const HOP: usize = 768;             // one picture of the mouth every 16 ms; a multiple of the 128-sample block

#[derive(Deserialize)]
struct Job {
    dict: String,
    body: String,
    vibrato: f64,
    tension: f64,
    pressure: f64,
    breathiness: f64,
    /// the singer's ring, 0..1: how far the tube just above the vocal folds is narrowed
    ring: f64,
    seconds: f64,
    phrases: Vec<Vec<Word>>,
}
#[derive(Deserialize)]
struct Word {
    text: String,
    /// per written syllable: its notes as [start, length, midi]; more than one is a held vowel
    syllables: Vec<Vec<[f64; 3]>>,
}

fn r() -> Segment {
    Segment { ipa: "ɹ".into(), ..Default::default() }
}

/// The word's sounds in exactly `n` sung syllables. With too many in the dictionary ("the-a-tre" on two
/// notes), the weakest vowel goes and its consonants move to a neighbour; with too few, the last vowel is held.
fn say(g: &EnglishG2P, text: &str, n: usize) -> Vec<SyllableParts> {
    let w = text.to_lowercase().replace(|c: char| !(c.is_alphabetic() || c == '\''), "");
    let (w, dropped_g) = match w.strip_suffix("in'") {
        Some(stem) => (format!("{stem}ing"), true),                // lookin' = looking with an n
        None => (if w == "an'" { "and".into() } else { w }, false),
    };
    let mut segs = g.word(&w, false);
    if dropped_g && let Some(l) = segs.last_mut() && l.ipa == "ŋ" {
        l.ipa = "n".into();
    }
    if text.to_lowercase().starts_with("an'") && segs.last().is_some_and(|s| s.ipa == "d") {
        segs.pop();
    }
    let mut parts = syllabify_segments(&segs);
    while parts.len() > n {
        // the weakest vowel, rather inside the word than at its end
        let end = parts.len() - 1;
        let i = (1..parts.len()).min_by_key(|&i| (match parts[i].nucleus.stress { Some(1) => 2, Some(2) => 1, _ => 0 }, i == end, parts[i].onset.len())).unwrap();
        let gone = parts.remove(i);
        let mut loose: Vec<Segment> = gone.onset;
        if gone.nucleus.ipa == "ɚ" { loose.push(r()); }
        loose.extend(gone.coda);
        // as many of its consonants as can begin a syllable go to the next one, the rest to the one before
        let mut cut = loose.len();
        if i < parts.len() {
            cut = (0..=loose.len()).find(|&c| is_english_onset(&[&loose[c..], &parts[i].onset[..]].concat())).unwrap_or(loose.len());
            parts[i].onset = [&loose[cut..], &parts[i].onset[..]].concat();
        }
        parts[i - 1].coda.extend_from_slice(&loose[..cut]);
    }
    for i in 1..parts.len() {                                    // "ɚ·aʊnd" is sung "ə·ɹaʊnd"
        if parts[i - 1].nucleus.ipa == "ɚ" && parts[i - 1].coda.is_empty() && parts[i].onset.is_empty() {
            parts[i - 1].nucleus.ipa = "ə".into();
            parts[i].onset.push(r());
        }
    }
    parts
}

fn main() {
    if let Err(e) = run() {
        eprintln!("{e}");
        std::process::exit(1);
    }
}

fn run() -> Result<(), String> {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let [input, output, ..] = &a[..] else { return Err("singer <job.json> <out.wav> <moves.tele> | singer <job.json> - --words".into()) };
    let show = a.iter().any(|x| x == "--words");
    let moves = a.get(2).ok_or("where should the movements go?")?;
    let job: Job = serde_json::from_str(&std::fs::read_to_string(input).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
    let mut text = String::new();
    flate2::read::GzDecoder::new(&std::fs::read(&job.dict).map_err(|e| e.to_string())?[..]).read_to_string(&mut text).map_err(|e| e.to_string())?;
    let mut g = EnglishG2P::new();
    g.load_dict(&text);

    let body = match job.body.as_str() { "female" => BODY_FEMALE, "child" => BODY_CHILD, _ => BODY_MALE };
    let mut v = HumanVoice::new(FS, body, 2);
    let first = job.phrases.first().and_then(|p| p.first()).ok_or("no words")?.syllables[0][0][2];
    v.set_source(&SourcePatch { f0: Some(midi_to_hz(first)), voiced: Some(true), pressure: Some(job.pressure), tension: Some(job.tension),
                                breathiness: Some(job.breathiness), ..Default::default() });
    v.set_articulation(&ArticPatch::default().with(ArticKey::Epilarynx, job.ring), None);
    let ipa = |s: &[Segment]| s.iter().map(|x| x.ipa.as_str()).collect::<String>();
    for phrase in &job.phrases {
        let mut notes: Vec<(f64, f64, SungNote)> = Vec::new();           // start, length
        for word in phrase {
            let parts = say(&g, &word.text, word.syllables.len());
            if parts.is_empty() { return Err(format!("no pronunciation for {:?}", word.text)); }
            if show {
                println!("{}\t{}\t{}", word.text, word.syllables.len(), parts.iter().map(|p| format!("{}{}{}", ipa(&p.onset), p.nucleus.ipa, ipa(&p.coda))).collect::<Vec<_>>().join("·"));
            }
            let last = parts.len() - 1;
            for (i, held) in word.syllables.iter().enumerate() {
                for (k, n) in held.iter().enumerate() {
                    let p = &parts[i.min(last)];
                    let hold = k > 0 || i > last;
                    let syl = Syllable { text: word.text.clone(), onset: if hold { vec![] } else { p.onset.clone() }, nucleus: p.nucleus.clone(),
                                         coda: if hold { vec![] } else { p.coda.clone() }, melisma: hold.then_some(true), ..Default::default() };
                    notes.push((n[0], n[1], SungNote { midi: n[2], beats: n[1], syl }));
                }
            }
        }
        for i in 1..notes.len() { notes[i - 1].2.beats = notes[i].0 - notes[i - 1].0; }       // no gaps inside a phrase
        let start = notes[0].0;
        let notes: Vec<SungNote> = notes.into_iter().map(|n| n.2).collect();
        let plan = plan_song(&notes, &SongOptions { body: job.body.as_str().into(), bpm: 60.0, t0: start, vibrato: job.vibrato });
        v.schedule(&plan.gestures);
    }
    if show { return Ok(()); }
    let mut out = vec![0f32; (job.seconds * FS) as usize];
    let (total, mut told) = (out.len(), 0);
    let (mut t, mut seen, mut pictures) = (VoiceTelemetry::default(), Vec::<f32>::new(), 0u32);
    for (i, block) in out.chunks_mut(128).enumerate() {
        if i * 128 % HOP == 0 {
            v.telemetry(&mut t);
            seen.extend([t.ph_len, t.or_len, t.velum_port, t.f0, t.voicing, t.p_lung, t.out_rms, t.noise_level, t.noise_node as f64, t.gate, t.clock].map(|x| x as f32));
            for part in [&t.artic, &t.ph_areas, &t.or_areas, &t.pressure_rms, &t.flow] { seen.extend_from_slice(part); }
            pictures += 1;
        }
        v.render(block);
        let p = i * 128 * 100 / total;
        if p > told { told = p; println!("{p}"); let _ = std::io::stdout().flush(); }
    }
    let mut m = Vec::with_capacity(48 + seen.len() * 4);
    m.extend(b"CHTL");
    for x in [1, FS as u32, HOP as u32, pictures, seen.len() as u32 / pictures, t.artic.len() as u32, t.ph_areas.len() as u32, t.or_areas.len() as u32, 0] { m.extend(x.to_le_bytes()); }
    for x in ["female", "child"].map(|b| (job.body == b) as u32 as f32) { m.extend(x.to_le_bytes()); }
    for x in seen { m.extend(x.to_le_bytes()); }
    std::fs::write(moves, m).map_err(|e| e.to_string())?;
    let mut b = Vec::with_capacity(44 + out.len() * 4);
    let size = out.len() as u32 * 4;
    b.extend(b"RIFF"); b.extend((36 + size).to_le_bytes()); b.extend(b"WAVEfmt "); b.extend(16u32.to_le_bytes()); b.extend(3u16.to_le_bytes()); b.extend(1u16.to_le_bytes());
    b.extend((FS as u32).to_le_bytes()); b.extend((FS as u32 * 4).to_le_bytes()); b.extend(4u16.to_le_bytes()); b.extend(32u16.to_le_bytes()); b.extend(b"data"); b.extend(size.to_le_bytes());
    for s in out { b.extend(s.to_le_bytes()); }
    std::fs::write(output, b).map_err(|e| e.to_string())
}
