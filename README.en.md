[简体中文](README.md) · **English** · [日本語](README.ja.md)

# dsh-xiumi-skill

[npm package](https://www.npmjs.com/package/dsh-xiumi-skill) · [DSH Market](https://dshmarket.com/p/huageshanqueyi/dsh-xiumi-skill/) · [GitHub Releases](https://github.com/huageshanqueyi/dsh-xiumi-skill/releases)

> **A DSH plugin for Xiumi and WeChat Official Account writing, formatting and draft editing.**

Built for campus media teams, Official Account operators and teams with shared typography rules. The included `xiumi-wechat-article` skill covers headlines and summaries, article creation, department-style formatting, cover and inline images, paste-ready HTML, pre-publish checks and revision comparisons.

- **Create new drafts:** generate WeChat-compatible HTML using the department spec or three alternative themes, with separate preview and paste versions.
- **Edit existing drafts:** edit simple text blocks through the Xiumi API, rejecting rich-text changes rather than flattening formatting, with backup, concurrent-edit checks and local recovery on save failure.
- **Offline review and comparison:** check selected layout rules and compare revisions locally in a browser without signing in to Xiumi or uploading drafts.

This independent open-source plugin is not an official Xiumi or WeChat product. It does not guarantee automatic publication: structural changes, image replacements, columns and covers require browser-assisted work; users confirm publication.

The package declares no dependencies, so `dsh plugin add` works from a bare checkout with nothing fetched yet.

## What the plugin does

| Capability | Detail |
|---|---|
| Skill registration | Registers the bundled `skills/xiumi-wechat-article` on the Host registry (`ctx.skills.register`) and undoes it completely on unload |
| Frontmatter parsing | A self-contained parser reads `name`, `description`, `whenToUse`, `metadata`, `disable-model-invocation` and `user-invocable` per the contract, with no third-party imports |
| Health tool | `xiumi_skill_health` re-validates the skill files and the live registry entry, and says "reload the plugin" when the file changed or broke instead of silently serving the old text |

`inject` declares only `skills`. `tools` is optional: a host without a tool registry still gets the skill, and a tool registry mounted later is picked up when it appears. An earlier build listed `tools` as a hard dependency, which failed the whole plugin activation — and lost the skill with it — on such a host; a test now guards that case.

The skill itself:

- **Writing**: three headline options (≤24 characters), a summary ≤60 characters, five body skeletons, pull quotes, a single closing action
- **Layout**: the department spec by default — 16px pure black, 1.8 line height, 1px letter spacing, 8px paragraph gap, 15px side padding, 2em first-line indent, justified, at most three text colours — plus `paper`, `ink` and `mint` themes
- **Images**: 2.35:1 and 1:1 covers, inline image sizing and compression, image-generation prompt templates
- **HTML output**: a single inline-styled file compatible with WeChat (no `<style>`, no JS, table borders inline), in a preview build and a paste build
- **Checks**: `check_article.py` verifies headline and summary length, outbound links, banned tags, overlong paragraphs and sensitive words, and under `theme: dept` walks the department spec line by line
- **Editing an existing draft** (automatic pagination; select a page with `--page`): `xiumi_cli.py list / check / pull / text / edit / push` requiring the original text-export baseline (draft identity, revision and content fingerprints); rejects rich-text alterations, reports business-level write failures, and saves a recovery file. Restoring stale or legacy backups requires explicit user-approved force.

## What's new in 1.8: offline checks and comparison

Two independent HTML tools are included. Open either file locally in a browser; no Xiumi login, Python or article upload is required.

- [Offline layout checks](skills/xiumi-wechat-article/assets/offline/xiumi-preflight.html): import HTML, preview at phone width, and navigate to issues. Covers a subset of the department typography rules, not the full Python checker.
- [Article comparison](skills/xiumi-wechat-article/assets/offline/xiumi-compare.html): import before/after HTML files, see side-by-side previews, and distinguish text, layout, image and insertion/deletion changes.

Download the HTML files from GitHub, or open them from `assets/offline/` under the skill resource root reported by DSH. GitHub source previews do not execute the pages. Remote images are placeholders; the previews are not exact WeChat client renderings.

## Install

Recommended: install the published npm package (replace `@latest` with a specific version if needed).

```bash
dsh plugin --profile desktop add dsh-xiumi-skill@latest
# Web profile
dsh plugin --profile web add dsh-xiumi-skill@latest
```

Or install from GitHub:

```bash
dsh plugin --profile web add github:huageshanqueyi/dsh-xiumi-skill
```

Or from a local checkout:

```bash
dsh plugin --profile web add /path/to/dsh-xiumi-skill
```

Use `desktop` instead of `web` for Desktop, or the name of your custom profile. For an existing GitHub install, run `dsh plugin --profile web update dsh-xiumi-skill` with the same profile name, then reload or restart DSH.

The plugin appears under Settings → Plugins with an icon of a page on off-white paper and one cinnabar highlight. Disabling it unregisters the skill as well.

On DSH 0.3 Web or Desktop, start a **Standard** session and type `/xiumi-wechat-article` to load the skill. The built-in Chat preset limits tools: it does not expose `xiumi_skill_health` and is not suitable for workflows that run local Xiumi scripts.

## Relation to the copy under `~/.dsh/skills`

The plugin registers a **runtime** skill (rank 250), which outranks a same-named file skill under `~/.dsh/skills` (rank 400). So:

- with the plugin enabled, the bundled copy is the one in effect;
- to change the skill, edit `skills/xiumi-wechat-article/` inside the package and reload the plugin;
- to use the file copy instead, disable the plugin and it takes over.

When both exist, `xiumi_skill_health` reports which one is registered and whether the file changed underneath it.

## Requirements

- DSH: retains the previous 0.2.2 / 0.3 declaration. Version 1.8.6 uses a bounded forward-installation range, `>=0.4.0-alpha.1 <0.5.0-0`, admitting later 0.4 prereleases and stable releases but excluding 0.5.0 (including prereleases) and above. Admission of an untested version does not guarantee runtime compatibility. The real Linux Node 24 host CI matrix is 0.3.0-rc.4, 0.3.0-rc.5, 0.4.0-alpha.1, 0.4.0-alpha.2, 0.4.0-alpha.3, 0.4.0-rc.1, 0.4.0-rc.2 and 0.4.1-alpha.1: skill registration, resources, read-only health, unload/reload and tarball installation/removal in isolated profiles. Future version strings are evaluated with the real DSH engine checker, not future host installations. Run `xiumi_skill_health` after updating; incompatible host APIs report an error or stop activation safely, and a verified host version remains the fallback. Use latest for everyday work. No Xiumi sign-in, live draft mutation, model requests or desktop UI validation was performed.
- Node.js: `^22.19.0 || >=24.0.0` (as declared by the package)
- Python 3.10+ for the layout and check scripts; Pillow 9+ for the image script
- Editing an existing draft needs a Xiumi account cookie and uid. New Windows logins use current-user DPAPI encryption; macOS/Linux use a local mode-0600 JSON file (not encrypted). Legacy files remain readable; run `xiumi_cli.py auth-migrate` locally for migration without network access or deleting the legacy location. See [credential migration and pagination](docs/CREDENTIALS.md).

The `xiumi_skill_health` tool reports the active resource root and package/skill versions, and checks known DSH profiles, legacy plugin directories and user/project skill copies. It is read-only and never synchronizes or removes files automatically. Profiles may intentionally use different versions.

## Tests

```bash
npm test
npm run test:skill
```

45 assertions covering frontmatter parsing (quotes, colons, block scalars, invalid names), skill registration and duplicate registration, the six health states (`ready` / `changed` / `invalid` / `unreadable` / `disposed` / `not_registered`), full teardown, and the case where reading `tools` throws and the skill must still register.

To check against the actual DSH host, install the official package into a separate throwaway directory and point the smoke test at it. No API key or Xiumi account is needed.

```bash
npm install --prefix /path/to/dsh-test @deepseek-ai/dsh@0.4.0-rc.2
npm run test:dsh -- /path/to/dsh-test
# Requires pnpm 12 on PATH; test the actual packed tarball
npm pack
npm run test:dsh-profile -- /path/to/dsh-test ./dsh-xiumi-skill-1.8.6.tgz
```

## Publishing to the community catalog

See [PUBLISHING.md](PUBLISHING.md): the market reads the awesome-dsh-plugin catalog, which lists only GitHub repositories with real code, at least one day old, declaring `dsh.bundle`.

## License

MIT
