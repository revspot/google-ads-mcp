# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- In-place editing tools: `google_ads_update_ad` (final/mobile URLs, display paths, URL suffix,
  tracking template, RSA headlines and descriptions), `google_ads_update_sitelink`,
  `google_ads_remove_asset_link`, `google_ads_update_campaign_bidding` (a campaign's own
  strategy and targets, e.g. target CPA on Maximize Conversions) and
  `google_ads_remove_negative_keywords` (ad group or campaign level).
- `ad_group_id` on `google_ads_add_sitelink_extension`, `google_ads_add_callout_extension` and
  `google_ads_add_structured_snippet` to attach assets at ad-group level; the add tools now
  return asset IDs so the edit and detach tools can be used afterwards.
- `final_url_suffix` and `tracking_url_template` on `google_ads_update_ad_group`.
- Publish-readiness hardening (CI workflows, secret scanning, release validation).
- Baseline unit tests for configuration, auth manager, and campaign manager.
- VirusTotal audit workflow and report generation script.
- OSS governance files (`CODE_OF_CONDUCT.md`, issue/PR templates, Dependabot).

### Fixed
- `login-customer-id` is now chosen per call instead of fixed to one MCC: an account the
  OAuth user can access directly logs in as itself, everything else falls back to the
  configured MCC. Accounts outside that MCC no longer fail with `USER_PERMISSION_DENIED`,
  and `google_ads_list_accounts` no longer lists them as "(inaccessible)".

### Changed
- Packaging metadata and build targets in `pyproject.toml`.
- Contributor setup and verification instructions.

### Security
- Added automated gitleaks and trufflehog scanning in CI.
- Added `.gitignore` rules for secret-bearing local files and generated artifacts.
