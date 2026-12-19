# Official MCP Registry publishing flow (PyPI, stdio)

Date: 2026-12-19. Primary sources only. Registry is still labelled "preview" in its docs.
Base: `https://raw.githubusercontent.com/modelcontextprotocol/registry/main/` (abbrev. `R/`).

## Sources
- R/docs/modelcontextprotocol-io/quickstart.mdx, package-types.mdx, authentication.mdx, versioning.mdx, faq.mdx, github-actions.mdx
- R/docs/reference/server-json/official-registry-requirements.md, CHANGELOG.md
- R/docs/reference/cli/commands.md
- Schema: https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json (saved to `.tmp/server.schema.json`)
- Latest release: https://github.com/modelcontextprotocol/registry/releases (v1.8.38, 2026-12-18, via GitHub API)

## 1. server.json
Latest released schema: **2025-12-11** (CHANGELOG: newest dated section; `draft/` is unreleased, 2026-01-01 URL is 404).
Older schema URLs are still hosted (2025-10-17 returns 200); `mcp-publisher validate` "checks for deprecated
schema versions and gives migration guidance" (commands.md). The docs do not state a hard cutoff, so use 2025-12-11.

Schema (`definitions.ServerDetail`): **required = name, description, version** only.
Optional: `$schema`, `title`, `repository`, `websiteUrl`, `packages`, `remotes`, `icons`, `_meta`.
- `name`: 3-200 chars, regex `^[a-zA-Z0-9.-]+/[a-zA-Z0-9._-]+$` (exactly one slash).
- `description`: 1-100 chars (maxLength 100). `title`: 1-100 chars. `version`: max 255, no ranges, not "latest".
- `repository`: required `url` (uri) and `source` ("github"); optional `id`, `subfolder`.
- Official registry additionally needs at least one of `packages`, `remotes`, or https `websiteUrl`.
- `packages[]`: required `registryType`, `identifier`, `transport`. Optional `version` (specific; ranges and "latest"
  rejected), `registryBaseUrl` (must be `https://pypi.org` for PyPI), `runtimeHint` (e.g. `uvx`), `runtimeArguments`,
  `packageArguments`, `environmentVariables[]` ({name, description, isRequired, isSecret, default, ...}), `fileSha256`.
- `transport`: `{ "type": "stdio" }`.
- OS/platform field: **none** in the schema (ServerDetail and Package have no such property). Mention Windows-only in
  `description`/`title`/README.
- Limits: whole server.json <= 128 KiB; each string in packages/remotes <= 4096 bytes; `_meta` only keeps
  `io.modelcontextprotocol.registry/publisher-provided` (<= 4 KiB). (official-registry-requirements.md)

Minimal example (description is <= 100 chars; adjust wording as needed):
```json
{
  "$schema": "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json",
  "name": "io.github.tingtmu/accessible-line-mcp",
  "title": "Accessible LINE",
  "description": "Read and send LINE Desktop messages on Windows via UI Automation, limited to an allowlist.",
  "version": "2.4.0",
  "repository": { "url": "https://github.com/tingtmu/accessible-LINE", "source": "github" },
  "packages": [
    {
      "registryType": "pypi",
      "registryBaseUrl": "https://pypi.org",
      "identifier": "accessible-line-mcp",
      "version": "2.4.0",
      "runtimeHint": "uvx",
      "transport": { "type": "stdio" }
    }
  ]
}
```
(`version` 2.4.0 is just the repo's current release; use the version actually on PyPI. The example description is
~95 chars; recount before use. `registryBaseUrl`/`runtimeHint` are optional; the docs' own PyPI example omits them.)

## 2. PyPI ownership verification (package-types.mdx)
Registry looks for `mcp-name: $SERVER_NAME` in the package README, i.e. the PyPI long description. May be hidden:
```
<!-- mcp-name: io.github.tingtmu/accessible-line-mcp -->
```
Name must equal server.json `name`. The token must be followed by newline, whitespace, an HTML tag, or `-->`; do not
glue punctuation (a trailing period) to it. Since it is read from PyPI's description, it must be in the published
release of the version being referenced: upload a release containing the line **before** `mcp-publisher publish`.

## 3. Namespace auth (authentication.mdx)
- `mcp-publisher login github`: device flow (prints code, go to https://github.com/login/device). Grants
  `io.github.<your-username>/*` personal namespace always. Org namespaces need org Owner and (currently) a PAT or
  GitHub Actions OIDC (issue #1468); not relevant for a personal account.
- Username case: the docs do not state a rule. Use the exact login `tingtmu` (all lowercase) as the owner is.
  Treat as unverified whether `io.github.TingTMU/` would be accepted.

## 4. Commands (commands.md, quickstart.mdx)
- Windows install (PowerShell, from quickstart; asset `mcp-publisher_windows_amd64.tar.gz`, arm64 also exists):
  `Invoke-WebRequest -Uri "https://github.com/modelcontextprotocol/registry/releases/latest/download/mcp-publisher_windows_amd64.tar.gz" -OutFile mcp-publisher.tar.gz; tar xf mcp-publisher.tar.gz mcp-publisher.exe`
  Assets also have `.sigstore.json` bundles; docs pin a version (v1.8.28 in examples) rather than `latest` in CI.
- `mcp-publisher init`: writes a `server.json` template, non-interactive, `TODO:` placeholders.
- `mcp-publisher validate [file]` **exists**: JSON syntax + schema + semantic checks + deprecated-schema check, no
  publishing, no login. Whether it needs network is not documented; the schema check is local logic.
- `mcp-publisher publish [PATH]`: validates against schema, posts to registry in the login token's URL; server then
  verifies package ownership and namespace.
- Offline validation with plain `jsonschema` is possible: schema is draft-07, self-contained (`$ref` are `#/definitions/...`).
  Download: https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json
  (`jsonschema.Draft7Validator(schema).validate(json.load(open("server.json")))`). It does not cover semantic checks
  (ownership, namespace, version-range heuristics, "at least one of packages/remotes/websiteUrl").

## 5. Versioning (versioning.mdx, faq.mdx)
- Server `version` is required; must be **unique per publication**; once published, version and metadata are
  immutable. Re-publishing the same version is therefore not allowed (rejected); to change metadata, publish a new version.
- No hard rule that it equals the package version, but best practice: align server version with package version
  (`version` and `packages[0].version` both = PyPI version). Semver recommended; ranges prohibited.
- Registry-only metadata fixes without a new PyPI release: use a semver prerelease like `2.4.0-1` (sorts before
  2.4.0, so it will not be "latest" if 2.4.0 is already published).
- Per release: bump both versions in server.json, release to PyPI (README must carry the mcp-name line), then
  `mcp-publisher login github` (token expiry => re-login) and `mcp-publisher publish`.
- Unpublish: `mcp-publisher status --status deleted <name> <version>` (hidden, never purged).
- GitHub Actions: documented, OIDC recommended (`mcp-publisher login github-oidc`, needs `id-token: write`, trigger on
  tag `v*`); can be wired after PyPI publish. Pin MCP_PUBLISHER_VERSION. (github-actions.mdx, commands.md)

## 6. Verify after publishing
`curl "https://registry.modelcontextprotocol.io/v0.1/servers?search=io.github.tingtmu/accessible-line-mcp"`
(quickstart.mdx). Response `{"servers":[{"server":{...},"_meta":{status,publishedAt,isLatest}}],"metadata":{count}}`.
Checked today: search for `io.github.tingtmu` returns `{"servers":[],"metadata":{"count":0}}` (nothing published yet).

## Open items / unverified
- Case sensitivity of the GitHub username in the namespace is not documented.
- Exact registry acceptance window for older `$schema` versions is not documented.
