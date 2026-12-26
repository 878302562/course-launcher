#!/usr/bin/env node
'use strict';

const { spawnSync } = require('node:child_process');
const path = require('node:path');
const fs = require('node:fs');
const { version } = require('./package.json');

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


function main() {
  const args = process.argv.slice(2);
  const [flag] = args;
  if (args.length > 1 || (args.length && !['--check','--update','--rollback','--activate','--help','--version'].includes(flag))) {
    throw Error('不支持这个参数。请勿把班级码写在命令中。');
  }
  if (flag === '--version') return console.log(version);
  if (flag === '--help') return console.log('晴野安装器。无参数安装或迁移。--update 更新，--check 查版本，--rollback 回退，--activate 重新授权。');
  if (Number(process.versions.node.split('.')[0]) < 18) throw Error('需要 Node.js 18 或以上版本。');
  if (process.platform === 'darwin') {
    const bundled = '/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS';
    if (fs.existsSync(path.join(bundled, 'codex'))) process.env.PATH += path.delimiter + bundled;
  }
  const py = detectPython();
  console.log('晴野安装器 v' + version + ' · Python ' + py.version);
  const child = spawnSync(py.exe, [...py.flags, path.join(__dirname, 'qingye.py'), ...args], { stdio:'inherit' });
  if (child.error) throw Error('无法启动晴野客户端。');
  process.exitCode = child.status ?? 1;
}
try { main(); } catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
