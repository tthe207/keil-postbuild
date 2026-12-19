#!/usr/bin/env python3
"""Create and validate Keil AfterMake BIN/HEX/MERGE/hex-tool configuration without building."""

from __future__ import annotations

import argparse
import html
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
import xml.etree.ElementTree as ET


# Keil key sequence: @L = linker output file name without path and extension (the Target's OutputName).
# Using it instead of the literal OutputName lets the commands follow later OutputName changes.
KEIL_OUTPUT = "@L"
FLASH_BASE = 0x08000000

# Arguments of the HEX step:
#   %2 OutputName  %3 MERGE|NOMERGE  %4 hex tool (optional)  %5 project path relative to root
#   %6 TargetName  %7 hex tool output folder under OBJ
POSTBUILD = r'''@echo off
setlocal EnableExtensions
set "ROOT=%~dp0.."

if /I "%~1"=="BIN" goto BIN
if /I "%~1"=="HEX" goto HEX
exit /b 2

:BIN
if "%~2"=="" exit /b 3
if "%~3"=="" exit /b 3
if not exist "%ROOT%\OBJ\%~3.axf" exit /b 4
if not exist "%ROOT%\OBJ\BIN" mkdir "%ROOT%\OBJ\BIN"
"%~2" --bin --output="%ROOT%\OBJ\BIN\%~3.bin" "%ROOT%\OBJ\%~3.axf"
exit /b %ERRORLEVEL%

:HEX
if "%~2"=="" exit /b 3
if not exist "%ROOT%\OBJ\%~2.hex" exit /b 4
if not exist "%ROOT%\OBJ\HEX" mkdir "%ROOT%\OBJ\HEX"
move /Y "%ROOT%\OBJ\%~2.hex" "%ROOT%\OBJ\HEX"
if errorlevel 1 exit /b %ERRORLEVEL%
if /I "%~3"=="MERGE" call :MERGE "%~2"
if errorlevel 1 exit /b %ERRORLEVEL%
if "%~4"=="" exit /b 0
if "%~7"=="" exit /b 3
if not exist "%~4" echo postbuild: hex tool not found: %~4
if not exist "%~4" exit /b 5
"%~4" "%ROOT%\OBJ\HEX\%~2.hex" --uvprojx "%ROOT%\%~5" --target "%~6" --out "%ROOT%\OBJ\%~7"
exit /b %ERRORLEVEL%

:MERGE
rem Boot+App merged hex: OBJ\MERGE\<OutputName>.hex
rem Boot drops its start-address (type 05) and EOF records; App hex follows unchanged.
rem Written as .bin first then renamed: transparent encryption tools may encrypt new .hex files
rem created by build-launched processes but leave .bin files alone, and renaming does not re-encrypt.
set "BOOTHEX=%ROOT%\OBJ\HEX\TARGET_BOOT.hex"
set "MERGEDIR=%ROOT%\OBJ\MERGE"
set "MERGETMP=%ROOT%\OBJ\MERGE\%~1.tmp.bin"
if not exist "%BOOTHEX%" echo MERGE: TARGET_BOOT.hex not found
if not exist "%BOOTHEX%" exit /b 6
if not exist "%MERGEDIR%" mkdir "%MERGEDIR%"
findstr /V /B /C:":00000001FF" /C:":04000005" "%BOOTHEX%" > "%MERGETMP%"
if errorlevel 1 goto MERGE_FAIL
type "%ROOT%\OBJ\HEX\%~1.hex" >> "%MERGETMP%"
if errorlevel 1 goto MERGE_FAIL
move /Y "%MERGETMP%" "%MERGEDIR%\%~1.hex" >nul
if errorlevel 1 goto MERGE_FAIL
exit /b 0

:MERGE_FAIL
if exist "%MERGETMP%" del /F /Q "%MERGETMP%"
exit /b 7
'''


@dataclass(frozen=True)
class FileFormat:
    encoding: str
    bom: bytes
    newline: str


@dataclass(frozen=True)
class TargetPlan:
    name: str
    output: str
    fromelf: str
    start: int
    end: int
    irom_start: int | None
    merge: bool
    hex_tool: str | None = None
    project_rel: str | None = None
    hex_tool_dir: str | None = None

    def bin_command(self) -> str:
        """Keil UserProg1Name; @L follows the Target's OutputName."""
        return f'cmd.exe /C call postbuild.cmd BIN "{self.fromelf}" "{KEIL_OUTPUT}"'

    def hex_command(self) -> str:
        """Keil UserProg2Name; adds tool path, project path, Target name and output folder when a hex tool is configured."""
        cmd = f'cmd.exe /C call postbuild.cmd HEX "{KEIL_OUTPUT}" "{"MERGE" if self.merge else "NOMERGE"}"'
        if self.hex_tool:
            cmd += f' "{self.hex_tool}" "{self.project_rel}" "{self.name}" "{self.hex_tool_dir}"'
        return cmd


def read_preserving_format(path: Path) -> tuple[str, FileFormat]:
    """Read a text file while detecting BOM, encoding, and newline style; no side effects."""
    data = path.read_bytes()
    if data.startswith(b"\xff\xfe"):
        return data[2:].decode("utf-16-le"), FileFormat("utf-16-le", b"\xff\xfe", "\r\n" if b"\r\n" in data else "\n")
    if data.startswith(b"\xfe\xff"):
        return data[2:].decode("utf-16-be"), FileFormat("utf-16-be", b"\xfe\xff", "\r\n" if b"\r\n" in data else "\n")
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8"), FileFormat("utf-8", b"\xef\xbb\xbf", "\r\n" if b"\r\n" in data else "\n")
    try:
        text = data.decode("utf-8")
        encoding = "utf-8"
    except UnicodeDecodeError:
        try:
            text = data.decode("gb18030")
            encoding = "gb18030"
        except UnicodeDecodeError as exc:
            raise ValueError(f"无法识别工程文件编码：{path}") from exc
    newline = "\r\n" if b"\r\n" in data else "\n"
    return text, FileFormat(encoding, b"", newline)


def encode_preserving_format(text: str, fmt: FileFormat) -> bytes:
    """Encode text with the detected encoding and BOM; no side effects."""
    return fmt.bom + text.encode(fmt.encoding)


def xml_value(block: str, tag: str) -> str | None:
    """Read a single-line XML element from a Target block; no side effects."""
    match = re.search(rf"<(?P<tag>{re.escape(tag)})>(?P<value>[^\r\n<]*)</(?P=tag)>", block)
    return html.unescape(match.group("value")).strip() if match else None


def replace_xml_value(block: str, tag: str, value: str) -> str:
    """Replace one existing single-line XML element while retaining indentation; returns the block."""
    escaped = html.escape(value, quote=False)
    pattern = re.compile(rf"^(?P<indent>[ \t]*)<{re.escape(tag)}>[^\r\n<]*</{re.escape(tag)}>(?P<ending>\r?)$", re.MULTILINE)
    updated, count = pattern.subn(lambda m: f"{m.group('indent')}<{tag}>{escaped}</{tag}>{m.group('ending')}", block, count=1)
    if count != 1:
        raise ValueError(f"Target 中缺少可修改的 <{tag}> 元素")
    return updated


def find_target_blocks(text: str) -> list[tuple[int, int, str]]:
    """Find Target XML blocks and their names; no side effects."""
    blocks = []
    for match in re.finditer(r"<Target(?:\s[^>]*)?>.*?</Target>", text, re.DOTALL):
        block = match.group(0)
        name = xml_value(block, "TargetName")
        output = xml_value(block, "OutputName")
        if not name or not output:
            raise ValueError("发现缺少 TargetName 或 OutputName 的 Target，无法安全统一配置")
        blocks.append((match.start(), match.end(), block))
    if not blocks:
        raise ValueError("工程文件中未找到 <Target> 元素")
    return blocks


def irom1_start(block: str) -> int | None:
    """Return the Target's IROM1 start address (OCR_RVCT4/StartAddress), or None if absent; no side effects."""
    match = re.search(r"<OCR_RVCT4>.*?<StartAddress>\s*([^<\s]+)\s*</StartAddress>", block, re.DOTALL)
    if not match:
        return None
    try:
        return int(match.group(1), 0)
    except ValueError:
        return None


def infer_fromelf(block: str, override: str | None) -> str:
    """Select the fromelf path for one Target; no side effects."""
    if override:
        return override
    toolset = (xml_value(block, "ToolsetName") or "").upper()
    compiler = (xml_value(block, "pCCUsed") or "").upper()
    ac6 = xml_value(block, "uAC6") == "1"
    if "ARMCLANG" in toolset or "ARMCLANG" in compiler or ac6:
        return r"$K\ARM\ARMCLANG\bin\fromelf.exe"
    return r"$K\ARM\ARMCC\bin\fromelf.exe"


def make_plan(text: str, override: str | None, hex_tool: str | None = None,
              project_rel: str | None = None, hex_tool_dir: str | None = None,
              no_merge: bool = False) -> list[TargetPlan]:
    """Build the unified BIN/HEX/MERGE/hex-tool plan for every Target; no side effects."""
    plans = []
    for start, end, block in find_target_blocks(text):
        name = xml_value(block, "TargetName")
        output = xml_value(block, "OutputName")
        assert name is not None and output is not None
        if hex_tool and '"' in name:
            raise ValueError(f"Target 名含双引号，无法安全传给 hex 工具：{name}")
        irom = irom1_start(block)
        if irom is None and not no_merge:
            raise ValueError(f"Target {name} 读不到 IROM1 起始地址，无法判断是否需要合成 Boot；确认后可用 --no-merge")
        merge = (not no_merge) and irom != FLASH_BASE
        plans.append(TargetPlan(name, output, infer_fromelf(block, override), start, end, irom, merge,
                                hex_tool, project_rel, hex_tool_dir))
    return plans


def replace_aftermake(block: str, plan: TargetPlan) -> str:
    """Rewrite one Target's AfterMake commands while preserving XML formatting; returns the block."""
    match = re.search(r"<AfterMake(?:\s[^>]*)?>.*?</AfterMake>", block, re.DOTALL)
    if not match:
        raise ValueError(f"Target {plan.name} 缺少 <AfterMake> 区块")
    after = match.group(0)
    after = replace_xml_value(after, "RunUserProg1", "1")
    after = replace_xml_value(after, "RunUserProg2", "1")
    after = replace_xml_value(after, "UserProg1Name", plan.bin_command())
    after = replace_xml_value(after, "UserProg2Name", plan.hex_command())
    return block[:match.start()] + after + block[match.end():]


def configure_project(text: str, plans: Iterable[TargetPlan]) -> str:
    """Apply the unified AfterMake plan to every Target; returns updated XML text."""
    updated = text
    # Replace from the end so earlier offsets remain valid.
    for plan in sorted(plans, key=lambda item: item.start, reverse=True):
        current = updated[plan.start:plan.end]
        current = replace_aftermake(current, plan)
        updated = updated[:plan.start] + current + updated[plan.end:]
    return updated


def validate(text: str, plans: Iterable[TargetPlan]) -> None:
    """Parse XML and verify every Target has the expected post-build commands; raises on failure."""
    ET.fromstring(text)
    blocks = {}
    for _, _, block in find_target_blocks(text):
        name = xml_value(block, "TargetName")
        if name in blocks:
            raise ValueError(f"工程中存在重复 TargetName：{name}")
        blocks[name] = block
    for plan in plans:
        block = blocks.get(plan.name)
        if block is None:
            raise ValueError(f"验证时找不到 Target：{plan.name}")
        after_match = re.search(r"<AfterMake(?:\s[^>]*)?>.*?</AfterMake>", block, re.DOTALL)
        if not after_match:
            raise ValueError(f"验证时找不到 AfterMake：{plan.name}")
        after = after_match.group(0)
        expected = {
            "RunUserProg1": "1",
            "RunUserProg2": "1",
            "UserProg1Name": plan.bin_command(),
            "UserProg2Name": plan.hex_command(),
        }
        for tag, value in expected.items():
            if xml_value(after, tag) != value:
                raise ValueError(f"Target {plan.name} 的 {tag} 验证失败：{xml_value(after, tag)!r}")


def validate_postbuild(path: Path) -> None:
    """Verify USER/postbuild.cmd matches the current template; raises on failure."""
    if not path.is_file():
        raise ValueError(f"找不到 {path}")
    if path.read_bytes() != POSTBUILD.replace("\n", "\r\n").encode("ascii"):
        raise ValueError(f"{path} 与当前模板不一致（可能是旧版或被手工修改），需重新 --apply")


def project_root(project: Path) -> Path:
    """Return the project root expected by the USER/postbuild.cmd layout; no side effects."""
    user_dir = project.parent
    if user_dir.name.upper() == "USER":
        return user_dir.parent
    return user_dir


def print_plan(project: Path, plans: list[TargetPlan], action: str) -> None:
    """Print the planned or completed changes; no side effects."""
    print(f"{action}: {project}")
    print(f"postbuild: {project_root(project) / 'USER' / 'postbuild.cmd'}")
    tool = plans[0].hex_tool if plans else None
    if tool:
        print(f"hex 工具: 开启 {tool}，输出到 OBJ\\{plans[0].hex_tool_dir}")
    else:
        print("hex 工具: 关闭（--no-hex-tool）")
    for plan in plans:
        irom = f"0x{plan.irom_start:08X}" if plan.irom_start is not None else "未知"
        merge = "合成 OBJ\\MERGE（需 OBJ\\HEX\\TARGET_BOOT.hex）" if plan.merge else "不合成"
        print(f"  {plan.name}: OutputName={plan.output}（命令用 {KEIL_OUTPUT} 自动跟随） IROM1={irom} {merge}")
        print(f"    BIN: {plan.bin_command()}")
        print(f"    HEX: {plan.hex_command()}")


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments; no side effects."""
    parser = argparse.ArgumentParser(description="Configure Keil uVision AfterMake BIN/HEX/MERGE/hex-tool processing.")
    parser.add_argument("--project", type=Path, required=True, help="path to the .uvprojx file")
    parser.add_argument("--fromelf", help="override the fromelf.exe path used by every Target")
    tool = parser.add_mutually_exclusive_group(required=True)
    tool.add_argument("--hex-tool", help="开启：HEX 移动（及合成）完成后调用的工具（绝对路径），用于生成烧录器镜像等")
    tool.add_argument("--no-hex-tool", action="store_true", help="明确不调用 hex 工具（必须先询问用户）")
    parser.add_argument("--hex-tool-dir", default="IMAGE", help="hex 工具的输出目录名，位于 OBJ 下，默认 IMAGE")
    parser.add_argument("--no-merge", action="store_true",
                        help="不生成 OBJ/MERGE 合成 hex（默认 IROM1 不在 0x08000000 的 Target 自动合成 Boot+App）")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="show and validate the expected configuration without writing")
    mode.add_argument("--apply", action="store_true", help="write postbuild.cmd and update the project")
    return parser.parse_args()


def main() -> int:
    """Run check or apply mode; returns a process exit code."""
    args = parse_args()
    project = args.project.resolve()
    if project.suffix.lower() != ".uvprojx":
        print(f"错误：目标文件不是 .uvprojx：{project}", file=sys.stderr)
        return 2
    if not project.is_file():
        print(f"错误：找不到工程文件：{project}", file=sys.stderr)
        return 2
    try:
        original, fmt = read_preserving_format(project)
        rel = None
        if args.hex_tool:
            if '"' in args.hex_tool or "%" in args.hex_tool:
                raise ValueError(f"hex 工具路径不能含引号或 %：{args.hex_tool}")
            if not re.fullmatch(r"[A-Za-z0-9_.-]+", args.hex_tool_dir):
                raise ValueError(f"输出目录名只能用字母、数字、下划线、点和横线：{args.hex_tool_dir}")
            rel = str(project.relative_to(project_root(project).resolve())).replace("/", "\\")
        plans = make_plan(original, args.fromelf, args.hex_tool, rel,
                          args.hex_tool_dir if args.hex_tool else None, args.no_merge)
        postbuild = project_root(project) / "USER" / "postbuild.cmd"
        if args.check:
            validate(original, plans)
            validate_postbuild(postbuild)
            print_plan(project, plans, "当前配置通过统一后处理检查")
            return 0
        updated = configure_project(original, plans)
        validate(updated, plans)
        postbuild.parent.mkdir(parents=True, exist_ok=True)
        postbuild.write_bytes(POSTBUILD.replace("\n", "\r\n").encode("ascii"))
        project.write_bytes(encode_preserving_format(updated, fmt))
        written, written_fmt = read_preserving_format(project)
        validate(written, plans)
        validate_postbuild(postbuild)
        if written_fmt != fmt:
            raise ValueError("写入后工程文件的编码、BOM 或换行风格发生变化")
        print_plan(project, plans, "已更新统一后处理配置")
        return 0
    except (OSError, ValueError, ET.ParseError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
