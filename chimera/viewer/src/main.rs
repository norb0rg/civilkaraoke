//! Turns Chimera's drawing code (TypeScript) into files the browser can run: viewer <from.ts> <to.js>
use oxc::{allocator::Allocator, codegen::Codegen, parser::Parser, semantic::SemanticBuilder, span::SourceType,
          transformer::{TransformOptions, Transformer}};
use std::path::Path;

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let (from, to) = (Path::new(&a[1]), Path::new(&a[2]));
    let text = std::fs::read_to_string(from).unwrap();
    let mem = Allocator::default();
    let read = Parser::new(&mem, &text, SourceType::from_path(from).unwrap()).parse();
    assert!(read.diagnostics.is_empty(), "{:?}", read.diagnostics);
    let mut program = read.program;
    let scopes = SemanticBuilder::new().with_enum_eval(true).build(&program).semantic.into_scoping();
    let done = Transformer::new(&mem, from, &TransformOptions::default()).build_with_scoping(scopes, &mut program);
    assert!(done.diagnostics.is_empty(), "{:?}", done.diagnostics);
    std::fs::write(to, Codegen::new().build(&program).code).unwrap();
}
