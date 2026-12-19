# keil-postbuild

一个给 AI 编程助手用的 skill（Claude Code / Alma / Codex 等支持 `SKILL.md` 的代理都能用），用来统一配置 Keil uVision 工程的编译后处理。

编译成功后自动：

1. 用 `fromelf` 把 `.axf` 转成 `OBJ\BIN\<输出名>.bin`
2. 把 `OBJ\<输出名>.hex` 移到 `OBJ\HEX\`
3. 工程带 bootloader 时（IROM1 不从 `0x08000000` 开始），自动把 bootloader 和应用合成一个完整的 hex：`OBJ\MERGE\<输出名>.hex`
4. 可选：再调用一个 hex 处理工具（比如 Release 里附带的 `hextool.exe`），输出到 `OBJ\<目录名>\`

文件名自动跟随 Keil 里的输出名（构建命令里用的是 Keil 的 `@L`），以后在 Keil 里改了输出名，不用重新配置。

## 🚀 一键安装：复制下面这段话发给你的 AI 代理

不用看后面的说明。把下面整段复制给你的 AI 编程助手（Claude Code、Codex、Alma 等），它会一步步问你、确认后再动手：

```text
请帮我安装并使用 keil-postbuild 这个 skill，仓库是 https://github.com/tthe207/keil-postbuild 。
按下面的步骤做。每一步需要我决定的地方，都先给我选项并附上推荐值，等我确认后再执行；一次只问一个问题。

1. 安装 skill
   - 判断你自己的 skills 目录（例如 Claude Code 是 ~/.claude/skills/，Alma 是 ~/.config/alma/skills/），告诉我准备装到哪里，我确认后再装。
   - 从 https://github.com/tthe207/keil-postbuild/archive/refs/heads/main.zip 下载，解压到一个新建的临时目录，
     把里面的 SKILL.md、scripts/、README.md、LICENSE 放进 <skills目录>/keil-postbuild/。
   - 读一遍 SKILL.md 和 README.md，之后严格按 skill 的流程操作。

2. 问我要不要生成烧录器镜像（必须问，不能默认跳过）
   - 选项 A：不用 hex 工具（脚本参数 --no-hex-tool）；选项 B：另外用附带的 hextool.exe 生成镜像（.apgf / .LoP100）。
   - 选 B 时：
     a. 问我 hextool.exe 放在哪个固定目录，推荐 C:\tools\hextool\ ，路径里不能有引号和 %。
     b. 从 https://github.com/tthe207/keil-postbuild/releases/latest/download/hextool.exe 下载到那个目录，
        运行一次 hextool.exe --help 确认能用。
     c. 问我输出目录名（位于 OBJ 下），推荐 IMAGE。

3. 确认 Keil 工程
   - 问我工程的 .uvprojx 路径。检查它是否在 <工程根目录>\USER\ 下、输出目录是否是 OBJ，
     列出所有 Target 的名字、输出名、器件型号、IROM1 起始地址给我看。
   - 如果 Keil 正开着这个工程，提醒我先关掉，或者改完后重新加载、关闭时不要保存。
   - 如果是 git 仓库，先告诉我当前 git status。

4. 预览改动
   - 运行 scripts/configure_keil_postbuild.py --check（选 A 带 --no-hex-tool；选 B 带 --hex-tool 和 --hex-tool-dir），
     把每个 Target 将要写入的 After Build 命令、是否合成 OBJ\MERGE 列给我，并提醒我：原来的 After Build 命令会被覆盖。
     第一次配置时 --check 报"不一致"是正常的。
   - 等我确认。

5. 写入并核验
   - 运行 --apply，再运行一次 --check 核验，给我看工程文件的 diff，确认只改了 AfterMake 那几行。

6. Bootloader（只要有 Target 的 IROM1 起始地址不是 0x08000000 就需要，和选 A 还是 B 无关）
   - 告诉我必须把 bootloader 的 hex 放到 <工程根目录>\OBJ\HEX\TARGET_BOOT.hex（固定文件名），
     合成 OBJ\MERGE 和 hextool 都要用它；如果我不想要合成文件，改用 --no-merge 重新配置。
   - 问我 bootloader hex 在哪，我同意的话帮我复制过去，并检查它从 0x08000000 开始、没有覆盖应用区。

7. 收尾
   - 告诉我在 Keil 里勾上 Output → Create HEX File，然后编译一次，
     成功后去 OBJ\BIN、OBJ\HEX、OBJ\MERGE（和 OBJ\<输出目录名>）里看结果；
     用文本编辑器打开 OBJ\MERGE 里的 hex，第一行应是 :02000004 开头的普通文本。
   - 删掉下载用的临时文件。不要替我编译或烧录。
```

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
    │   └─ TARGET_BOOT.hex  ← 工程带 bootloader 时，需要你手动放这个文件
    ├─ MERGE\<输出名>.hex   ← 第 3 步 bootloader + 应用合成（仅带 bootloader 的 Target）
    └─ IMAGE\               ← 第 4 步 hex 工具的输出（目录名可改）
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

`--hex-tool` 和 `--no-hex-tool` 必须二选一，不给会直接报错。

不用 hex 工具：

```text
python scripts\configure_keil_postbuild.py --project USER\xxx.uvprojx --no-hex-tool --check
python scripts\configure_keil_postbuild.py --project USER\xxx.uvprojx --no-hex-tool --apply
```

附加 hex 工具：

```text
python scripts\configure_keil_postbuild.py --project USER\xxx.uvprojx ^
  --hex-tool "C:\tools\hextool\hextool.exe" --hex-tool-dir IMAGE --apply
```

- `--hex-tool`：工具的**绝对路径**，路径里不能有双引号和 `%`
- `--no-hex-tool`：明确不调用 hex 工具
- `--hex-tool-dir`：输出目录名，位于 `OBJ` 下，默认 `IMAGE`
- `--no-merge`：不生成 `OBJ\MERGE` 合成 hex（默认 IROM1 不从 `0x08000000` 开始的 Target 自动合成）
- `--check` 要带上和 `--apply` 时相同的参数，否则会校验失败；它也会检查 `postbuild.cmd` 是否和当前模板一致

### 合成 hex（OBJ\MERGE）

把 `TARGET_BOOT.hex` 去掉入口地址记录和结束记录，后面接上应用 hex，得到一个可以直接整片烧录的完整 hex，入口地址用应用的。

合成时先写成 `<输出名>.tmp.bin`，再改名成 `.hex`。原因：有些透明加密软件会把 Keil 编译时拉起的进程新建的 `.hex`、`.txt` 文件加密，但不加密 `.bin`，改名也不会触发加密。如果你的电脑没有这类软件，这样做也没有副作用。

工具会以这样的参数被调用，任何接受这些参数的程序都可以：

```text
<工具> OBJ\HEX\<输出名>.hex --uvprojx <工程> --target <Target名> --out OBJ\<目录名>
```

工具返回非 0 时，Keil 编译会显示失败。

`postbuild.cmd` 的返回码：

| 返回码 | 含义 |
|---|---|
| 2 | 未知步骤 |
| 3 | 缺少参数 |
| 4 | 找不到 `.axf` / `.hex` |
| 5 | 找不到 hex 工具 |
| 6 | 找不到 `OBJ\HEX\TARGET_BOOT.hex`（合成时） |
| 7 | 合成写入或改名失败 |
| 其他 | hex 工具自己的返回码 |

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

- 会覆盖每个 Target 原有的 After Build 命令，也会用模板覆盖 `USER\postbuild.cmd`（手工加过的步骤会丢）
- hex 工具路径和 Target 名是写死在工程里的：移动工具或改 Target 名后，要重新跑一遍 `--apply`；输出名改了则不用
- 改工程时如果 Keil 正开着这个工程，改完要重新加载；关闭时如果提示保存工程选"否"，否则 Keil 可能把旧配置存回去
- 只负责配置，不会替你编译或烧录
- 生成的镜像请先烧一片验证再批量使用，附件按原样提供，不保证适用于你的硬件

## 许可证

MIT
