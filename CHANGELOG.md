# Changelog

## v0.6.0

- Breaking change for Rust callers using the parser and rule APIs directly. Use syn 3 for file and attribute types passed to or returned by these APIs. The CLI interface is unchanged.
- Update direct and transitive dependencies, including syn 3.0.10. Update OpenSpec to 2.4.1 and refresh pinned CI actions.
- Isolate package verification builds and restore the previous archive and checksum if handoff fails. Report cleanup failures.

## v0.5.5

- Resolve workspace lint inputs from the workspace root so running from a member package reports the same violations, including file-length and function-length.

## v0.5.4

- Fix function-length checks to use the opening and closing brace lines, and file-length checks to count production code after test modules.
- Share configuration resolution, file discovery, and Rust ASTs within each lint run. Subsequent runs read the latest source files.
- Share JSON path traversal across locale checks and separate CLI argument handling from library rule execution.
- Update compatible Rust dependencies, OpenSpec to 1.16.0, and install-action to v2.90.1. Install Node.js 24 in CI for OpenSpec.

## v0.5.3

- Update GitHub Actions to their latest releases and pin action revisions.
- Update serde_json to 1.0.154 and refresh compatible transitive Rust dependencies.
- Retain syn 2.0.119 because syn 3 changes AST types exposed by the public library API; migrating them requires a breaking release.

## v0.5.2

- Update direct and transitive Rust dependencies to their latest compatible versions.

## v0.5.1

- Align the standard structure rule thresholds with the existing KatanA AST lint baseline.
- Set the catalog defaults for `function-length` and `nesting-depth` to 30 lines and 3 levels.
- Preserve the built-in `file-length` split of 200 lines for source files and 300 lines for Rust test module files.
- Skip redundant post-merge checks after release PRs have already passed preflight.

## v0.5.0

- Introduce `KalRunError` enum to distinguish between violations, configuration errors, and system errors.
- Update `try_from_workspace` and `try_assert_clean` to return `Result<_, KalRunError>` (**breaking change**).
- Add `--json` and `--text` flags to `kal check` for temporary reporter mode overrides.
- Refine CLI exit code mapping: `Violations` → exit 1, `Configuration`/`System` → exit 2.

## v0.4.0

- Introduce `kal` CLI binary for standalone linting.
- Add `kal check` command to execute the standard rule catalog.
- Support stable exit codes (0: clean, 1: violations, 2: errors).
- Refactor library internals to support graceful error handling via `try_*` APIs.
- Share the same rule catalog, `kal.json` interpretation, and reporter backend between API and CLI.

## v0.3.0

- Introduce `KatanaAstLint` one-line repository runner.
- Centralize rule metadata and implementation in a new Rule Catalog.
- Add support for workspace-level `kal.json` discovery.
- Migrate internal engine to a catalog-driven architecture.
- Maintain backward compatibility for `AstLinterOps` and individual rule APIs.

## v0.2.0

- Introduce `kal.json` configuration support.
- Add support for source roots, severities, and thresholds.
- Implement Violation Reporter with JSON and Text modes.

## v0.1.0

- Bootstrap `katana-ast-lint` as a library-only crate.
- Migrate KatanA AST lint rules out of the KatanA workspace.
- Add repository quality gates, CI, release workflow, and OpenSpec planning.
