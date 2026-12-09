# Changelog

All notable changes to this plugin are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this plugin adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `sandboxed-sf-cli`: run `sf` inside an NVIDIA OpenShell sandbox where the agent never holds a
  Salesforce credential. The gateway mints tokens with an External Client App and the proxy
  injects them only at the org's My Domain host.

## [0.3.0] — 2026-12-04

### Changed

- Updated skills: `platform-trust-archive-manage`.

## [0.2.0] — 2026-11-20

### Changed

- Updated skills: `platform-trust-archive-manage`.

## [0.1.0] — 2026-08-24

### Added

- Initial release. Configure Shield Platform Encryption fields and key models
  (`platform-encryption-configure`), and search, restore, monitor, analyze, mask, or erase
  archived records with Salesforce Archive (`platform-trust-archive-manage`).
