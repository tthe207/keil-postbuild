---
name: keil-postbuild
description: Configure generic Keil uVision projects to use a shared USER/postbuild.cmd after-build workflow. Create or update the post-build script, rewrite every firmware Target's AfterMake commands to generate BIN and organize HEX output, optionally chain an extra HEX-processing tool, preserve project encoding and line endings, and validate the resulting XML and command mappings. Use when a user asks to create, repair, unify, or inspect Keil post-build BIN/HEX generation. 中文触发词：配置 Keil 后处理、生成 postbuild.cmd、统一修改 uvprojx 构建后命令、整理 BIN 和 HEX 输出。
---

# Keil post-build configuration

Use this skill when the task is to make a Keil uVision project consistently produce firmware artifacts after a successful build.

The workflow creates `USER/postbuild.cmd` and updates every target in the selected `.uvprojx` that has an output name. Each target receives two enabled `AfterMake` commands:

- `BIN`: convert `OBJ/<OutputName>.axf` to `OBJ/BIN/<OutputName>.bin` with Keil `fromelf.exe`.
- `HEX`: move `OBJ/<OutputName>.hex` to `OBJ/HEX/<OutputName>.hex`, then optionally run an extra HEX tool.

The helper preserves the existing `.uvprojx` encoding, BOM, and LF/CRLF style. It edits the XML in place without reserializing the complete document, so unrelated formatting and project settings remain unchanged.

## Required checks before applying

1. Identify the project root and the exact `.uvprojx` file. If there are multiple project files, select one explicitly with `--project`.
2. Read the current file and inspect its raw bytes. Record the current Git status and diff for the `.uvprojx` and `USER/postbuild.cmd`.
3. Confirm that the project uses Keil `AfterMake` fields and that every target to be configured has a non-empty `OutputName`.
4. Run the helper in check mode first:

```text
python scripts/configure_keil_postbuild.py --project <path-to-project.uvprojx> --check
```

Review the target plan and the proposed command paths before applying it.

## Apply the configuration

Only apply after the requested scope is clear:

```text
python scripts/configure_keil_postbuild.py --project <path-to-project.uvprojx> --apply
```

Use `--fromelf` when the project requires a non-default tool path. The default is selected from the Target toolset (`$K\ARM\ARMCC\bin\fromelf.exe` for ARMCC/ARM-ADS and `$K\ARM\ARMCLANG\bin\fromelf.exe` for ARMCLANG):

```text
python scripts/configure_keil_postbuild.py \
  --project <path-to-project.uvprojx> \
  --fromelf '$K\ARM\ARMCC\bin\fromelf.exe' \
  --apply
```

### Optional: extra HEX tool

Add `--hex-tool` (absolute path) to run another program after the HEX has been moved, e.g. a tool that turns the HEX into an offline-programmer image. `--hex-tool-dir` names its output folder under `OBJ` (default `IMAGE`):

```text
python scripts/configure_keil_postbuild.py \
  --project <path-to-project.uvprojx> \
  --hex-tool 'C:\tools\mytool\mytool.exe' \
  --hex-tool-dir IMAGE \
  --apply
```

The tool is invoked from `postbuild.cmd` as:

```text
<hex-tool> OBJ\HEX\<OutputName>.hex --uvprojx <project> --target <TargetName> --out OBJ\<hex-tool-dir>
```

Expected layout: the `.uvprojx` lives in `<root>\USER\`, Keil outputs to `<root>\OBJ\` with "Create HEX File" enabled. The tool path must be absolute and stable (e.g. `C:\tools\hextool\hextool.exe`); if it moves, re-run `--apply`.

When the tool is the bundled `hextool.exe` (see README): it reads the Target's Device and IROM1 start. If IROM1 does not start at 0x08000000, the user must place the bootloader at `OBJ\HEX\TARGET_BOOT.hex` (fixed name, starts at 0x08000000, ends below IROM1); tell the user this when applying, because the build fails without it.

Any tool that accepts these arguments works. A non-zero exit code from the tool fails the Keil build step, so errors show up in Build Output. HEX step exit codes: 4 hex missing, 5 tool missing, otherwise the tool's own exit code. Without `--hex-tool` the HEX step only moves the file. `--check` must be given the same `--hex-tool` / `--hex-tool-dir` values that were applied.

The script writes `USER/postbuild.cmd` as an ASCII batch file with CRLF line endings. It returns a non-zero status when a required Target block, `AfterMake` block, `OutputName`, or XML parse result is invalid.

## Validation after applying

Run the helper's verification mode again, then inspect the diff:

```text
python scripts/configure_keil_postbuild.py --project <path-to-project.uvprojx> --check
```

Also verify:

- every intended Target has `RunUserProg1=1` and `RunUserProg2=1` in `AfterMake`;
- `UserProg1Name` calls `postbuild.cmd BIN` with that Target's `OutputName`;
- `UserProg2Name` calls `postbuild.cmd HEX` with the same `OutputName` (plus tool arguments when configured);
- `USER/postbuild.cmd` exists and is referenced relative to the Keil project working directory;
- XML parses successfully after the edit;
- the diff contains only the script and intended project configuration changes;
- `git diff --check` passes;
- no build or flash command is run unless the user separately requests it.

If uVision has the project open, tell the user to reload it; otherwise uVision may save its in-memory settings over the change.

Do not rewrite the `.uvprojx` through a general XML serializer. Do not change Target names, output names, compiler settings, linker settings, memory layout, device settings, or source files as part of this skill. Existing AfterMake user commands are replaced.

## Limits

The skill configures artifact generation only. It does not prove that Keil's working directory is `USER`, that `fromelf.exe` is installed, that the generated BIN is suitable for a bootloader, or that the HEX/BIN contents are safe for hardware. Those items require environment or hardware validation.
