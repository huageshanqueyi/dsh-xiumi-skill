# Changelog

## 1.8.0

- Added standalone, browser-local HTML layout check and before/after comparison.
- Skill resources are resolved from the Host-provided base directory rather than assuming a file-skill installation.
- Package/SKILL versions are synchronized; health checks report known installation copies read-only.
- Added Python offline smoke tests, CI matrix and tagged GitHub release packaging.
- Added npm repository metadata, public publish configuration and Japanese documentation to the package.
- Improved local credential handling, read-only authentication checks, redacted errors, and safe browser operation planning. Legacy credentials remain readable.
- No automatic npm publish or live Xiumi modifications as part of tests.
