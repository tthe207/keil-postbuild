# keil-postbuild

一个给 AI 编程助手用的 skill（Claude Code / Alma / Codex 等支持 `SKILL.md` 的代理都能用），用来统一配置 Keil uVision 工程的编译后处理。

编译成功后自动：

1. 用 `fromelf` 把 `.axf` 转成 `OBJ\BIN\<输出名>.bin`
2. 把 `OBJ\<输出名>.hex` 移到 `OBJ\HEX\`
3. 可选：再调用一个 hex 处理工具（比如 Release 里附带的 `hextool.exe`），输出到 `OBJ\<目录名>\`

## 工程目录要求

skill 按下面的目录结构工作，`.uvprojx` 要放在 `USER` 目录里，编译输出目录是 `OBJ`：

```text
<工程根目录>\
├─ USER\
│   ├─ xxx.uvprojx          ← Keil 工程文件
│   └─ postbuild.cmd        ← skill 自动生成
└─ OBJ\                     ← Keil 的输出目录（Output 页的 Select Folder for Objects）
    ├─ <输出名>.axf / .hex  ← Keil 编译产物
    ├─ BIN\<输出名>.bin     ← 第 1 步生成
    ├─ HEX\<输出名>.hex     ← 第 2 步移入
    │   └─ TARGET_BOOT.hex  ← 使用 hextool 且工程带 bootloader 时，需要你手动放这个文件
    └─ IMAGE\               ← 第 3 步 hex 工具的输出（目录名可改）
```

Keil 里还需要：

- `Options for Target → Output`：勾选 **Create HEX File**，输出目录设为 `..\OBJ\`
- `Options for Target → User`：After Build 的两个槽位由 skill 自动填写，不用手动改

## 安装 skill

把 `keil-postbuild` 目录放进你的代理的 skills 目录，例如：

- Claude Code：`~/.claude/skills/keil-postbuild/`
- Alma：`~/.config/alma/skills/keil-postbuild/`

然后对代理说"给这个 Keil 工程配置后处理"之类的话即可。需要 Python 3.10 以上。

## 直接用脚本

只生成 BIN 和整理 HEX：

```text
python scripts\configure_keil_postbuild.py --project USER\xxx.uvprojx --check
python scripts\configure_keil_postbuild.py --project USER\xxx.uvprojx --apply
```

附加 hex 工具：

```text
python scripts\configure_keil_postbuild.py --project USER\xxx.uvprojx ^
  --hex-tool "C:\tools\hextool\hextool.exe" --hex-tool-dir IMAGE --apply
```

- `--hex-tool`：工具的**绝对路径**，路径里不能有双引号和 `%`
- `--hex-tool-dir`：输出目录名，位于 `OBJ` 下，默认 `IMAGE`
- `--check` 要带上和 `--apply` 时相同的 `--hex-tool` / `--hex-tool-dir`，否则会校验失败

工具会以这样的参数被调用，任何接受这些参数的程序都可以：

```text
<工具> OBJ\HEX\<输出名>.hex --uvprojx <工程> --target <Target名> --out OBJ\<目录名>
```

工具返回非 0 时，Keil 编译会显示失败。

## 附件 hextool.exe 使用说明

Release 里附带的 `hextool.exe` 是我自己在用的 hex 处理工具，把 Keil 生成的 hex 转成脱机烧录器用的镜像文件。Windows 单文件 exe，不需要安装 Python。

### 放在哪

放到一个**固定目录**，比如 `C:\tools\hextool\hextool.exe`，配置时把这个绝对路径传给 `--hex-tool`。以后不要移动它，移动了要重新跑一遍 `--apply`。

目录里只需要这一个 exe。双击打开图形界面时，会在同目录生成一个 `p100gen_settings.json` 记住上次的选项，可以忽略。

### 支持的芯片

- STM32F103VE / STM32F103RE / STM32F103VG
- GD32F103VE / GD32F103RE / GD32F103VG（按同型号 STM32 处理）

芯片型号从工程里对应 Target 的器件设置自动读取，不在列表里会报错。

### Bootloader（TARGET_BOOT.hex）

hextool 会读取 Target 的 **IROM1 起始地址**（`Options for Target → Target → IROM1 Start`）：

- 从 `0x08000000` 开始：认为没有 bootloader，直接用应用 hex 生成。
- 不是从 `0x08000000` 开始（比如 `0x08005000`）：认为前面有 bootloader，必须在
  **`OBJ\HEX\TARGET_BOOT.hex`** 放一份 bootloader 的 hex，生成时自动合并。

`TARGET_BOOT.hex` 是**固定文件名**，所有 Target 共用同一个。要求：

- 从 `0x08000000` 开始
- 结束地址不能超过 IROM1 起始地址（不能和应用区重叠）

缺文件、地址不对都会报错，Keil 编译显示失败。boot 和应用之间的空隙填 `0xFF`。

### 生成什么

在 `OBJ\<目录名>\`（默认 `OBJ\IMAGE\`）里生成两个同名文件：

- `<输出名>.apgf`：boot 和应用合并成一整段
- `<输出名>.LoP100`：boot 和应用作为两个固件分别放入

烧录参数是固定写死的，不能通过参数修改：

- `.apgf`：块擦除、逐个比较校验、读保护 Level-0、中速、3.3V、蜂鸣器开、自动解除读保护
- `.LoP100`：块擦除、校验、自动解除读保护、烧录完自动运行

### 单独使用

- 双击打开：图形界面，选芯片、hex、（可选）boot 和输出路径即可生成。
- 命令行：`hextool.exe --help` 查看参数。

## 注意

- 会覆盖每个 Target 原有的 After Build 命令
- 改工程时如果 Keil 正开着这个工程，改完要重新加载；关闭时如果提示保存工程选"否"，否则 Keil 可能把旧配置存回去
- 只负责配置，不会替你编译或烧录
- 生成的镜像请先烧一片验证再批量使用，附件按原样提供，不保证适用于你的硬件

## 许可证

MIT
