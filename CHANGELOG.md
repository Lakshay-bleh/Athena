# Changelog

Notable changes to Athena. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- One app instead of twelve entries: "Athena" opens a window with everything in it, and each part is a page there. install.sh takes the old entries away; going back to the version before brings them back.
- One command for the terminal, `athena`: alone it opens the window, and `athena scan`, `athena check`, `athena notes`, `athena cameras` and more. `athena --help` lists them. install.sh puts it into `~/.local/bin`, and `--remove` takes it out again.
- All Python code is one package, `athena/`, and the tests are in `tests/`. Other programs can use the hand tracking: `from athena import eyes, hand`. `pip install .` works too. An installation from before goes on working until its next update has run.
