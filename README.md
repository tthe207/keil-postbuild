# keil-postbuild

一个给 AI 编程助手用的 skill（Claude Code / Alma / Codex 等支持 `SKILL.md` 的代理都能用），用来统一配置 Keil uVision 工程的编译后处理。

编译成功后自动：

- 用 `fromelf` 把 `.axf` 转成 `OBJ\BIN\<输出名>.bin`
- 把 `OBJ\<输出名>.hex` 移到 `OBJ\HEX\`
- 可选：再调用一个你指定的工具处理这个 hex（比如生成烧录器镜像），输出到 `OBJ\<目录名>\`

## 特点

- 一次配置工程里的**所有 Target**，生成共用的 `USER\postbuild.cmd`
- 直接改 `.uvprojx` 里的 After Build 字段，**保留原文件编码、BOM 和换行**，不动其他任何设置
- 带 `--check` 预览/校验模式，写入后自动回读核验

## 安装

把 `keil-postbuild` 目录放进你的代理的 skills 目录，例如：

- Claude Code：`~/.claude/skills/keil-postbuild/`
- Alma：`~/.config/alma/skills/keil-postbuild/`

然后对代理说“给这个 Keil 工程配置后处理”之类的话即可。

## 直接用脚本

```text
python scripts/configure_keil_postbuild.py --project USER\xxx.uvprojx --check
python scripts/configure_keil_postbuild.py --project USER\xxx.uvprojx --apply
```

附加 hex 工具：

```text
python scripts/configure_keil_postbuild.py --project USER\xxx.uvprojx ^
  --hex-tool "C:\tools\mytool\mytool.exe" --hex-tool-dir IMAGE --apply
```

工具会以这样的参数被调用，任何接受这些参数的程序都可以：

```text
<工具> OBJ\HEX\<输出名>.hex --uvprojx <工程> --target <Target名> --out OBJ\<目录名>
```

工具返回非 0 时，Keil 编译会显示失败。

## 附件

Release 里附带了一个我自己在用的 hex 处理工具示例（Windows 单文件 exe），满足上面的调用约定。仅供参考，按原样提供，不保证适用于你的硬件。

## 注意

- 会覆盖每个 Target 原有的 After Build 命令
- 改工程时如果 Keil 正开着这个工程，改完要重新加载，否则 Keil 可能把旧配置存回去
- 只负责配置，不会替你编译或烧录

## 许可证

MIT
