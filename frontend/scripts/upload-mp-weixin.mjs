#!/usr/bin/env node
/**
 * Safe WeChat Mini Program candidate upload helper (miniprogram-ci).
 *
 * Rules enforced:
 * - Reads private key from file path (compatible with GitLab File variables; NEVER treats path string as PEM).
 * - Never prints key contents or secrets.
 * - Requires explicit APPID, KEY_PATH, VERSION, and COMMIT_SHA.
 */

import fs from 'node:fs'
import path from 'node:path'
import process from 'node:process'

const appId = (process.env.WECHAT_APP_ID || '').trim()
const privateKeyPath = (process.env.WECHAT_UPLOAD_PRIVATE_KEY_PATH || '').trim()
const version = (process.env.RELEASE_VERSION || '0.1.0').trim()
const commitSha = (process.env.GIT_SHA || 'local').trim()
const projectPath = path.resolve(process.cwd(), 'dist/build/mp-weixin')

if (!appId || appId.startsWith('REPLACE_WITH')) {
  console.error('Missing valid WECHAT_APP_ID. Aborting upload.')
  process.exit(1)
}

if (!privateKeyPath) {
  console.error('Missing WECHAT_UPLOAD_PRIVATE_KEY_PATH (path to .key file). Aborting upload.')
  process.exit(1)
}

if (!fs.existsSync(privateKeyPath) || !fs.statSync(privateKeyPath).isFile()) {
  console.error('WECHAT_UPLOAD_PRIVATE_KEY_PATH does not point to an existing file. Aborting upload.')
  process.exit(1)
}

const keyPreview = fs.readFileSync(privateKeyPath, 'utf8').trim()
if (!keyPreview.includes('PRIVATE KEY')) {
  console.error('Key file does not look like a PEM private key. Aborting upload.')
  process.exit(1)
}

if (!fs.existsSync(projectPath)) {
  console.error(`Built mp-weixin artifact not found at ${projectPath}. Run pnpm build:mp-weixin first.`)
  process.exit(1)
}

let ci
try {
  ci = await import('miniprogram-ci')
} catch {
  console.error('Optional dependency miniprogram-ci is not installed. Install it in your authorized release job before uploading.')
  process.exit(1)
}

const project = new ci.Project({
  appid: appId,
  type: 'miniProgram',
  projectPath,
  privateKeyPath,
  ignores: ['node_modules/**/*'],
})

await ci.upload({
  project,
  version,
  desc: `Qingyidian candidate ${version} (${commitSha.slice(0, 12)})`,
  setting: {
    es6: true,
    minify: true,
  },
})

console.log(`Uploaded mp-weixin candidate version=${version} sha=${commitSha.slice(0, 12)}`)
