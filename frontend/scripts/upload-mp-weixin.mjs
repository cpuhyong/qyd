#!/usr/bin/env node
/**
 * Safe WeChat Mini Program candidate upload helper (miniprogram-ci).
 *
 * Rules enforced:
 * - Reads private key from file path (compatible with CI File variables; NEVER treats path string as PEM).
 * - Never prints key contents or secrets.
 * - Supports --dry-run to validate AppID, key file format, built artifact, and miniprogram-ci loading without uploading.
 */

import fs from 'node:fs'
import path from 'node:path'
import process from 'node:process'

const isDryRun = process.argv.includes('--dry-run')

function resolveAppId() {
  const fromEnv = (process.env.WECHAT_APP_ID || '').trim()
  if (fromEnv) return fromEnv
  const manifestPath = path.resolve(process.cwd(), 'src/manifest.json')
  if (fs.existsSync(manifestPath)) {
    try {
      const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'))
      return String(manifest?.['mp-weixin']?.appid || '').trim()
    } catch {
      return ''
    }
  }
  return ''
}

const appId = resolveAppId()
const privateKeyPath = (
  process.env.WECHAT_UPLOAD_PRIVATE_KEY_PATH || '/data/secrets/wechat-upload.key'
).trim()
const version = (process.env.RELEASE_VERSION || '0.1.0').trim()
const commitSha = (process.env.GIT_SHA || 'local').trim()
const robot = Number(process.env.WECHAT_CI_ROBOT || '1')
const desc = (
  process.env.RELEASE_DESC || `Qingyidian ${version} (${commitSha.slice(0, 12)})`
).trim()
const projectPath = path.resolve(
  process.cwd(),
  (process.env.MP_PROJECT_PATH || 'dist/build/mp-weixin').trim(),
)

if (!appId || appId.startsWith('REPLACE_WITH') || !/^wx[a-zA-Z0-9]{10,}$/.test(appId)) {
  console.error('Missing valid WECHAT_APP_ID (expected wx...). Aborting upload.')
  process.exit(1)
}

if (!privateKeyPath) {
  console.error('Missing WECHAT_UPLOAD_PRIVATE_KEY_PATH (path to .key file). Aborting upload.')
  process.exit(1)
}

if (!fs.existsSync(privateKeyPath) || !fs.statSync(privateKeyPath).isFile()) {
  console.error(
    `WECHAT_UPLOAD_PRIVATE_KEY_PATH does not point to an existing file (${privateKeyPath}). Aborting upload.`,
  )
  process.exit(1)
}

const keyPreview = fs.readFileSync(privateKeyPath, 'utf8').trim()
if (!keyPreview.includes('PRIVATE KEY')) {
  console.error('Key file does not look like a PEM private key. Aborting upload.')
  process.exit(1)
}

if (!fs.existsSync(projectPath) || !fs.existsSync(path.join(projectPath, 'app.json'))) {
  console.error(
    `Built mp-weixin artifact not found at ${projectPath}. Run VITE_MP_API_ORIGIN=https://<domain> pnpm build:mp-weixin first.`,
  )
  process.exit(1)
}

if (!Number.isInteger(robot) || robot < 1 || robot > 30) {
  console.error('WECHAT_CI_ROBOT must be an integer between 1 and 30.')
  process.exit(1)
}

let ci
try {
  const mod = await import('miniprogram-ci')
  ci = mod.default || mod
} catch {
  console.error('Dependency miniprogram-ci is not installed. Run pnpm install in frontend/ first.')
  process.exit(1)
}

if (isDryRun) {
  console.log(
    `DRY_RUN_OK appid=${appId} version=${version} robot=${robot} projectPath=${projectPath} ciLoaded=${typeof ci?.upload === 'function'}`,
  )
  process.exit(0)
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
  desc,
  robot,
  setting: {
    es6: true,
    minify: true,
  },
})

console.log(`UPLOAD_OK appid=${appId} version=${version} sha=${commitSha.slice(0, 12)} robot=${robot}`)
