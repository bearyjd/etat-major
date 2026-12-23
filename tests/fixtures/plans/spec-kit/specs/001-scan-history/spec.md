# Feature Specification: Scan History

**Feature Branch**: `001-scan-history`  
**Created**: 2026-05-15  
**Status**: Approved  
**Input**: User description: "Keep past scans so a user can compare
today's network with last week's."

## Clarifications

### Session 2026-05-15

- Q: Are scans shared between devices? → A: No, they stay on one device.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Compare two scans (Priority: P1)

As a user, I want to compare two scans so I notice a new device.

**Independent Test**: Record two scans and open the comparison.

**Acceptance Scenarios**:

1. **Given** two saved scans, **When** the user opens the comparison,
   **Then** new hosts are listed first.
2. **Given** one saved scan, **When** the user opens the comparison, **Then** it says why it is empty.

### Edge Cases

- What happens when the storage is full?

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST save each completed scan with its date.
- **FR-002**: The system MUST delete these when a user asks:
  - one scan
  - all scans
- **FR-003**: The system MUST serve history at `/system/history`.
- **FR-004**: The system MUST keep [NEEDS CLARIFICATION: how many scans?]

### Key Entities *(include if feature involves data)*

- **Scan**: A dated list of hosts.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A comparison of 200 hosts opens in under one second.
