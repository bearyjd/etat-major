---

description: "Task list for scan history"
---

# Tasks: Scan History

**Input**: Design documents from `specs/001-scan-history/`

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Prepare storage.

- [X] T001 [P] Add the scan table in src/history/schema.kt
- [x] T002 Add a migration test in
  tests/history/MigrationTest.kt

**Checkpoint**: Storage is ready.

## Phase 2: User Story 1 - Compare two scans (Priority: P1)

### Tests for User Story 1

- [ ] T003 [P] [US1] Test the comparison in tests/history/CompareTest.kt

### Implementation for User Story 1

- [X] T004 [US1] Implement the comparison in src/history/Compare.kt
- [ ] T005 [US1] Register the route `/system/history`

## Dependencies & Execution Order

- Phase 1 blocks Phase 2.
