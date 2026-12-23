## Purpose
Turn a saved scan into a file that another tool can read.

## ADDED Requirements

### Requirement: Export a scan
The app SHALL write a saved scan to a CSV file.

#### Scenario: One scan
- **WHEN** the user exports a scan
- **THEN** a CSV file with one row per host is saved
