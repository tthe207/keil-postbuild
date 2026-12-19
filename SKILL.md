---
name: keil-postbuild
description: Configure generic Keil uVision projects to use a shared USER/postbuild.cmd after-build workflow. Create or update the post-build script, rewrite every firmware Target's AfterMake commands to generate BIN, organize HEX output, merge Boot+App hex for Targets behind a bootloader, and optionally chain an extra HEX-processing tool, preserve project encoding and line endings, and validate the resulting XML and command mappings. Use when a user asks to create, repair, unify, or inspect Keil post-build BIN/HEX generation. 中文触发词：配置 Keil 后处理、生成 postbuild.cmd、统一修改 uvprojx 构建后命令、整理 BIN 和 HEX 输出、合成 Boot 和 App、生成烧录器镜像。
---

# Keil post-build configuration

Use this skill when the task is to make a Keil uVision project consistently produce firmware artifacts after a successful build.

The workflow creates `USER/postbuild.cmd` (ASCII, CRLF) and updates every Target in the selected `.uvprojx` that has an output name. Each Target receives two enabled `AfterMake` commands:

| Step | What it does | Output |
|---|---|---|
| `BIN` | Keil `fromelf.exe` converts `OBJ/<OutputName>.axf` | `OBJ/BIN/<OutputName>.bin` |
| `HEX` | moves `OBJ/<OutputName>.hex` | `OBJ/HEX/<OutputName>.hex` |
| `MERGE` (inside HEX, automatic) | Boot + App merged hex for Targets whose IROM1 does not start at 0x08000000 | `OBJ/MERGE/<OutputName>.hex` |
| hex tool (inside HEX, **must ask the user**) | optional extra tool, e.g. offline-programmer images | `OBJ/<hex-tool-dir>/...` |

Both commands pass the Keil key sequence `@L` instead of the literal OutputName, so the artifact names follow later OutputName changes in Keil without re-running this skill.

The helper preserves the existing `.uvprojx` encoding, BOM, and LF/CRLF style. It edits the XML in place without reserializing the complete document, so unrelated formatting and project settings remain unchanged.

## Required checks before applying

1. Identify the project root and the exact `.uvprojx` file. If there are multiple project files, select one explicitly with `--project`. Expected layout: the `.uvprojx` lives in `<root>\USER\`, Keil outputs to `<root>\OBJ\` with "Create HEX File" enabled.
2. Read the current file and inspect its raw bytes. Record the current Git status and diff for the `.uvprojx` and `USER/postbuild.cmd`. If an existing `USER/postbuild.cmd` contains hand-written steps, tell the user that `--apply` replaces it with the template.
3. Confirm that the project uses Keil `AfterMake` fields and that every Target to be configured has a non-empty `OutputName`.
4. Read each Target's IROM1 start (`OCR_RVCT4/StartAddress`). Targets not starting at 0x08000000 have a bootloader in front and get the MERGE step; they require `OBJ\HEX\TARGET_BOOT.hex` (exact name; check for misspellings such as `TRAGET_BOOT.hex`, check that it starts at 0x08000000 and ends below IROM1). Tell the user, because the build step fails without it. If the user does not want merged hex files, use `--no-merge`.
5. **Ask the user whether to chain an extra hex tool — every time, before check or apply.** Do not decide silently and do not default to skipping it. Offer options, for example:
   - "Use a hex tool (e.g. the bundled `hextool.exe` for offline-programmer images)" — ask for its absolute path and the output folder name under `OBJ` (default `IMAGE`), and verify the tool exists;
   - "No hex tool".
   The script enforces this: it refuses to run unless exactly one of `--hex-tool <path>` or `--no-hex-tool` is given.
6. If uVision has the project open, tell the user to close it first, or to reload the project afterwards and not save the old one; otherwise uVision may save its in-memory settings over the change.
7. Run the helper in check mode with the chosen options and review the printed plan (hex tool on/off, IROM1 and MERGE per Target, both commands):

```text
python scripts/configure_keil_postbuild.py --project <path-to-project.uvprojx> --hex-tool '<tool.exe>' --hex-tool-dir IMAGE --check
python scripts/configure_keil_postbuild.py --project <path-to-project.uvprojx> --no-hex-tool --check
```

Check mode validates the current project and `postbuild.cmd`; on a project that has not been configured (or was configured by an older version) it reports a mismatch, which is expected before the first apply.

## Apply the configuration

Only apply after the requested scope and the hex-tool choice are clear:

```text
python scripts/configure_keil_postbuild.py --project <path-to-project.uvprojx> --hex-tool 'C:\tools\hextool\hextool.exe' --hex-tool-dir IMAGE --apply
python scripts/configure_keil_postbuild.py --project <path-to-project.uvprojx> --no-hex-tool --apply
```

Options:

- `--fromelf <path>`: override the fromelf path. The default follows the Target toolset (`$K\ARM\ARMCC\bin\fromelf.exe` for ARMCC/ARM-ADS, `$K\ARM\ARMCLANG\bin\fromelf.exe` for ARMCLANG).
- `--hex-tool-dir <name>`: output folder under `OBJ` for the hex tool (default `IMAGE`; letters, digits, `_`, `.`, `-`).
- `--no-merge`: do not generate `OBJ/MERGE` hex for any Target. Also needed when a Target's IROM1 start cannot be read.
- `--check` must be given the same hex-tool and merge options that were applied.

Resulting commands:

```text
BIN: cmd.exe /C call postbuild.cmd BIN "<fromelf.exe>" "@L"
HEX: cmd.exe /C call postbuild.cmd HEX "@L" "MERGE|NOMERGE" ["<hex tool>" "<project path relative to root>" "<TargetName>" "<hex-tool-dir>"]
```

### MERGE details

- Boot lines are copied without their start-address (type 05) and EOF records, then the App hex follows unchanged. The result is a valid Intel HEX whose entry point is the App's.
- The merged content is first written as `OBJ\MERGE\<OutputName>.tmp.bin` and then renamed to `.hex`. Reason: some transparent file-encryption software encrypts new `.hex`/`.txt` files created by processes Keil launches (cmd redirection, copy, PowerShell and temp-then-move were all encrypted in testing), but leaves `.bin` files alone, and renaming does not re-encrypt. Do not "simplify" this back to writing the `.hex` directly.
- The output folder name is ASCII (`MERGE`) on purpose so `postbuild.cmd` stays pure ASCII.

### Hex tool details

When enabled, after the HEX (and MERGE) step `postbuild.cmd` runs:

```text
<hex-tool> OBJ\HEX\<OutputName>.hex --uvprojx <project> --target <TargetName> --out OBJ\<hex-tool-dir>
```

Any tool that accepts these arguments works. The tool path must be absolute and stable (e.g. `C:\tools\hextool\hextool.exe`); the tool path and TargetName are written literally into the project, so moving the tool or renaming a Target requires re-running `--apply`.

When the tool is the bundled `hextool.exe` (see README): it reads the Target's Device and IROM1 start; if IROM1 is not at 0x08000000 it also requires `OBJ\HEX\TARGET_BOOT.hex` and merges it into the programmer images.

### postbuild.cmd exit codes

| Code | Meaning |
|---|---|
| 2 | unknown step |
| 3 | missing argument |
| 4 | `.axf` / `.hex` not found |
| 5 | hex tool not found |
| 6 | `OBJ\HEX\TARGET_BOOT.hex` not found (MERGE) |
| 7 | merge write or rename failed |
| other | the hex tool's own exit code |

MERGE runs before the hex tool; if MERGE fails, the hex tool is skipped. A non-zero exit code shows up in Keil's Build Output.

## Validation after applying

Run the helper's check mode again with the same options, then inspect the diff. Also verify:

- every intended Target has `RunUserProg1=1` and `RunUserProg2=1` in `AfterMake`;
- `UserProg1Name` calls `postbuild.cmd BIN ... "@L"` and `UserProg2Name` calls `postbuild.cmd HEX "@L" ...` with the expected MERGE flag and hex-tool arguments;
- `USER/postbuild.cmd` exists, is pure ASCII with CRLF, and matches the template (check mode verifies this);
- XML parses successfully after the edit;
- the diff contains only the script and intended project configuration changes;
- `git diff --check` passes;
- no build or flash command is run unless the user separately requests it.

Optional local dry run of the HEX/MERGE step without building: copy `USER/postbuild.cmd`, `OBJ/HEX/TARGET_BOOT.hex` and an existing app hex (as `OBJ/<name>.hex`) into a temporary folder with the same layout, and call `postbuild.cmd HEX "<name>" "MERGE"` from its `USER` folder through a small launcher `.bat`. Agent shells may set `NoDefaultCurrentDirectoryInExePath=1`, which stops cmd from finding `postbuild.cmd` in the current folder; clear it in the launcher (`set NoDefaultCurrentDirectoryInExePath=`). Keil itself does not set it. Then parse the merged hex (checksums, one EOF, entry = App's) and compare its memory image with boot + app. A dry run from the agent shell cannot show whether an encryption tool would encrypt the result; only a real Keil build can.

Do not rewrite the `.uvprojx` through a general XML serializer. Do not change Target names, output names, compiler settings, linker settings, memory layout, device settings, or source files as part of this skill. Existing AfterMake user commands are replaced.

## Limits

The skill configures artifact generation only. It does not prove that Keil's working directory is `USER`, that `fromelf.exe` or the hex tool are installed, that the generated BIN is suitable for a bootloader, or that the HEX/BIN/image contents are safe for hardware. Those items require environment or hardware validation. Ask the user to build once and check `OBJ\BIN`, `OBJ\HEX`, `OBJ\MERGE` (first line should be a plain `:02000004...` record, not encrypted bytes) and, if enabled, `OBJ\<hex-tool-dir>`.
