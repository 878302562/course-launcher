<img src="./qingye.svg" width="76" height="76" alt="晴野" />

# 晴野亚马逊运营套件

在 **Codex** 中使用 21 项亚马逊运营技能，涵盖选品、文案、广告和经营分析。请向授课方领取班级码。

## 一条命令

在电脑的交互式终端中执行，整行复制即可。

```sh
npx -y https://github.com/878302562/course-launcher/archive/refs/tags/v1.1.0.tar.gz
```

1. 先确认电脑有 Node.js 18+（含 npx）、Python 3.10+ 和支持插件安装的 Codex CLI。建议使用仍受支持的 Node.js LTS 版本。
2. 看到安装确认时输入 `y` 并回车。接下来在终端本人输入班级码，输入时屏幕不会显示字符，再按回车。要取消请在确认时直接回车。
3. 完成后打开 Codex 的插件列表，查看并启用套件。如果已经检测到套件缓存，程序会跳过安装，请先核对已有插件的来源和状态。旧版本不会被自动替换。

**不要把班级码放进命令、聊天、截图或 GitHub Issue。** 安装器不接受 `--key` 参数。如果由 AI 帮忙，请让它只在交互式终端启动命令，后续由你自己操作。

## 只检查，不安装

```sh
npx -y https://github.com/878302562/course-launcher/archive/refs/tags/v1.1.0.tar.gz --check
```

此命令检查本机运行环境及安装脚本的一致性，不请求班级码，也不登记设备。[复制安装提示词或查询班级名额](https://course-installer.xingmingwang93.workers.dev/)

## 安装过程与数据范围

- 本仓库只提供启动器。无需 GitHub 账号，也不需要访问课程方的私有仓库。无需全局安装 npm 包。
- 启动器通过 HTTPS 获取课程站点的 [install.py](https://course-installer.xingmingwang93.workers.dev/v2/install.py)，在内存中核对 SHA-256 后运行。校验失败将停止，请向授课方索取更新版本。启动器不接收班级码。
- 确认安装后，Python 安装脚本向该课程站点发送班级码和设备标识摘要。首次获准下载时登记名额。相同班级和设备摘要重试不重复计数，重装系统可能改变摘要。
- 验证通过后，安装脚本下载并校验插件包，解压到用户主目录的 `.course-installer`，在 Codex 中注册本地插件来源并安装。原厂授权与第三方服务条件继续适用。原厂更新可能覆盖课程版外观。
- 遇到找不到命令的提示，请分别检查 `npx --version`、`python3 --version`（Windows 可用 `py -3 --version`）及 `codex plugin add --help`。终端需能访问 GitHub 及课程站点。

## 仓库说明

启动器使用 Node.js 内置模块，没有第三方 npm 依赖。package.json 中的 `private: true` 用于避免意外发布到 npm 注册表，GitHub 源码包可公开下载。
