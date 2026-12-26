#!/usr/bin/env node
'use strict';

const { spawnSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const https = require('node:https');
const path = require('node:path');
const fs = require('node:fs');
const { version } = require('./package.json');

const INSTALLER = 'https://course-installer.xingmingwang93.workers.dev/v2/install.py';
const SHA256 = 'd689a132e65a269bead4861ef88373c0b484f69dba6f03833064de2046fcf90e';
const SUITE = 'wohu-amazon-ops-suite';
const MAX_SIZE = 64 * 1024;

function detectPython() {
  const choices = process.platform === 'win32'
    ? [['py', '-3'], ['python'], ['python3']] : [['python3'], ['python']];
  const probe = 'import sys;print(".".join(map(str,sys.version_info[:3])));sys.exit(sys.version_info < (3,10))';
  for (const [exe, ...args] of choices) {
    const flags = [...args, '-I', '-B', '-X', 'utf8'];
    const result = spawnSync(exe, [...flags, '-c', probe], {
      encoding: 'utf8', timeout: 8000, stdio: ['ignore', 'pipe', 'ignore']
    });
    if (result.status === 0) return { exe, flags, version: result.stdout.trim() };
  }
  throw Error('需要 Python 3.10 或更高版本。请安装后重新打开终端，再运行本命令。');
}

function checkCodex(py) {
  // Check local commands and manifests without waiting for unrelated remote catalogs.
  const probe = [
    'import os, shutil, subprocess, sys',
    'from pathlib import Path',
    'if not shutil.which("codex"): sys.exit(11)',
    'for args in [["marketplace", "add", "--help"], ["add", "--help"]]:',
    '    r = subprocess.run(["codex", "plugin", *args], capture_output=True, timeout=12)',
    '    if r.returncode: sys.exit(12)',
    'home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()',
    'cache = home / "plugins" / "cache"',
    'present = any(cache.glob("*/" + sys.argv[1] + "/*/.codex-plugin/plugin.json"))',
    'print("present" if present else "absent")'
  ].join('\n');
  const r = spawnSync(py.exe, [...py.flags, '-c', probe, SUITE], {
    encoding: 'utf8', timeout: 30000, stdio: ['ignore','pipe','ignore']
  });
  if (r.status === 11) throw Error('未找到 codex 命令。请先安装 Codex CLI，并确认终端可执行 codex --version。');
  if (r.status !== 0) throw Error('请检查 Codex CLI 是否支持 codex plugin marketplace add 和 codex plugin add。');
  return r.stdout.trim() === 'present';
}

function download() {
  return new Promise((resolve, reject) => {
    const request = https.get(INSTALLER, { signal: AbortSignal.timeout(30000) }, res => {
      if (res.statusCode !== 200) {
        res.resume();
        return reject(Error('安装服务响应异常（HTTP ' + res.statusCode + '），未跟随跳转。'));
      }
      let size = 0;
      const chunks = [];
      res.on('error', reject);
      res.on('data', chunk => {
        size += chunk.length;
        if (size > MAX_SIZE) res.destroy(Error('脚本超出大小限制。'));
        else chunks.push(chunk);
      });
      res.on('end', () => {
        const raw = Buffer.concat(chunks);
        if (!res.complete || createHash('sha256').update(raw).digest('hex') !== SHA256) {
          return reject(Error('安装脚本与本版校验值不符，已停止。请向课程方确认新版本。'));
        }
        resolve(raw.toString('utf8'));
      });
    });
    request.on('error', reject);
  });
}

async function main() {
  const args = process.argv.slice(2);
  const [flag] = args;
  if (args.length > 1 || (flag && !['--check','--help','--version'].includes(flag))) {
    throw Error('仅支持 --check、--help、--version。请勿将班级码写在命令中。');
  }
  if (flag === '--version') return console.log(version);
  if (flag === '--help') return console.log('不加参数安装到 Codex。--check 仅检查环境和脚本，不登记设备。请在终端交互输入班级码。');
  if (Number(process.versions.node.split('.')[0]) < 18) throw Error('需要 Node.js 18 或以上版本。');
  if (process.platform === 'darwin') {
    const bundled = '/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS';
    if (fs.existsSync(path.join(bundled, 'codex'))) process.env.PATH += path.delimiter + bundled;
  }
  console.log('晴野课程插件安装器 v' + version + ' · Codex');
  const py = detectPython();
  console.log('Python ' + py.version + ' 可用');
  const present = checkCodex(py);
  console.log('Codex 插件命令可用');
  if (present) {
    console.log('检测到本地已有该套件的缓存，跳过重复安装。请在 Codex 插件列表中核对启用状态。');
    if (!flag) return;
  }
  if (!flag && (!process.stdin.isTTY || !process.stdout.isTTY)) {
    throw Error('请在电脑的交互终端执行安装命令，不能通过管道输入班级码。');
  }
  const source = await download();
  console.log('Cloudflare 安装脚本校验通过。');
  if (flag === '--check') return console.log('检查完成，未登记设备。');
  console.log('请核对授权服务 ' + new URL(INSTALLER).origin);
  // The child owns the terminal. No code is accepted by this launcher.
  const child = spawnSync(py.exe, [...py.flags, '-c', source], {stdio:'inherit'});
  if (child.error) throw Error('无法启动 Python 安装脚本。');
  if (child.status !== 0) {
    process.exitCode = child.status || 1;
    return;
  }
  if (checkCodex(py)) console.log('已检测到本地插件文件。请在 Codex 插件列表查看启用状态。');
  else console.log('未检测到新插件文件。如已取消，无需操作。');
}

main().catch(error => {
  const network = error.code || error.name === 'AbortError';
  console.error(network ? '连接安装服务失败，请确认网络、系统时间和 HTTPS 证书后重试。' : error.message);
  process.exitCode = 1;
});
