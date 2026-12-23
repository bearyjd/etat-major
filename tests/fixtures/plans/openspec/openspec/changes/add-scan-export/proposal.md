# Proposal

## Why

People copy scan results by hand into a report.

They make mistakes when they do.

## What Changes

- Add an export button to a saved scan
- **BREAKING**: remove the copy button

### File formats

CSV first, then JSON.

```text
host,seen
```

## Impact

- `src/export/`
