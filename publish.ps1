<#
.SYNOPSIS
    一键把 GeekCleaner 发布到 GitHub：创建仓库 / 提交 / 推送 / 打 tag。
.DESCRIPTION
    凭证放在本地 publish.config.json 指向的 token 文件，绝不写入仓库、.git/config 或命令行。
    推送 tag 后由 .github/workflows/build.yml 自动构建 exe 并发布 Release。
#>
param(
    [string]$Config = "publish.config.json",
    [switch]$NoTag
)

$ErrorActionPreference = "Stop"
# GitHub REST API 要求 TLS 1.2；PS 5.1 默认可能仍是 TLS 1.0
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
# 便携环境兜底：允许用 GIT_EXE 指定 git.exe，自动补进 PATH
if ($env:GIT_EXE -and (Test-Path $env:GIT_EXE)) {
    $env:PATH = "$(Split-Path -Parent $env:GIT_EXE);$env:PATH"
}
if (-not (Get-Command git -CommandType Application -ErrorAction SilentlyContinue)) {
    throw "未找到 git.exe；请安装 Git for Windows，或设置 GIT_EXE 指向 git.exe"
}
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

if (-not (Test-Path $Config)) {
    Copy-Item "publish.config.example.json" $Config
    Write-Host "已生成 $Config，请先填写 GitHubUser，并把 PAT 写入 TokenFile 指向的文件后重跑。" -ForegroundColor Yellow
    exit 0
}

$cfg = Get-Content $Config -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($k in @("GitHubUser", "RepoName", "Visibility", "TokenFile")) {
    if (-not $cfg.$k) { throw "配置缺少字段：$k" }
}
if ($cfg.GitHubUser -eq "YOUR_GITHUB_USERNAME") { throw "请先填写 GitHubUser" }
if ($cfg.Visibility -notin @("public", "private")) { throw "Visibility 只能是 public 或 private" }

$tokenPath = Join-Path $root $cfg.TokenFile
if (-not (Test-Path $tokenPath)) { throw "未找到凭证文件：$tokenPath（内容应为一行 PAT）" }
$token = (Get-Content $tokenPath -Raw).Trim()
if (-not $token) { throw "凭证文件为空" }

$headers = @{
    Authorization = "Bearer $token"
    Accept        = "application/vnd.github+json"
    "User-Agent"  = "GeekCleaner-Publish"
}
$owner   = $cfg.GitHubUser
$repo    = $cfg.RepoName
$repoApi = "https://api.github.com/repos/$owner/$repo"

# 仓库已存在则直接连接，不重复创建
$exists = $false
try {
    Invoke-RestMethod -Method Get -Uri $repoApi -Headers $headers | Out-Null
    $exists = $true
} catch {
    $exists = $false
}
if (-not $exists) {
    $body = @{
        name         = $repo
        private      = ($cfg.Visibility -eq "private")
        description  = "Windows software uninstaller, leftover cleaner and read-only disk space analyzer"
        has_issues   = $true
        has_wiki     = $false
        has_projects = $false
    } | ConvertTo-Json
    Invoke-RestMethod -Method Post -Uri "https://api.github.com/user/repos" `
        -Headers $headers -Body $body -ContentType "application/json" | Out-Null
    Write-Host "仓库已创建：$owner/$repo ($($cfg.Visibility))" -ForegroundColor Green
} else {
    Write-Host "仓库已存在，跳过创建：$owner/$repo" -ForegroundColor Green
}

if (-not (Test-Path ".git")) {
    git init -b main | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "git init 失败" }
}

$name = $cfg.CommitName
if (-not $name) { $name = $owner }
$email = $cfg.CommitEmail
if (-not $email) { $email = "$owner@users.noreply.github.com" }
git config user.name $name
git config user.email $email

git add -A
$pending = git status --porcelain
if ($pending) {
    git commit -m "Initial import: GeekCleaner" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "git commit 失败" }
    Write-Host "已提交 $(($pending | Measure-Object).Count) 个变更" -ForegroundColor Green
} else {
    Write-Host "工作区无改动，跳过提交"
}
git branch -M main

$remote = "https://github.com/$owner/$repo.git"
# 不用 `git remote get-url`（远端不存在时会写 stderr，在 Stop 模式下被当作终止错误）
$remotes = @(git remote)
if ($remotes -notcontains "origin") {
    git remote add origin $remote
} else {
    git remote set-url origin $remote
}

# Git 2.31+ 支持用环境变量注入 config：token 不进命令行、不进 .git/config
try {
    $env:GIT_CONFIG_COUNT   = "1"
    $env:GIT_CONFIG_KEY_0   = "http.extraheader"
    $env:GIT_CONFIG_VALUE_0 = "AUTHORIZATION: Bearer $token"

    # git 的进度信息走 stderr；临时放行，避免 PowerShell 5.1 误判为终止错误
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        git push -u origin main
        if ($LASTEXITCODE -ne 0) { throw "git push main 失败" }
        Write-Host "代码已推送到 main" -ForegroundColor Green

        if (-not $NoTag) {
            $tag = $cfg.Tag
            if (-not $tag) { $tag = "v1.0.0" }
            git tag -f $tag | Out-Null
            git push -f origin $tag
            if ($LASTEXITCODE -ne 0) { throw "推送 tag 失败" }
            Write-Host "已推送 tag $tag，GitHub Actions 将自动构建并发布 Release" -ForegroundColor Green
        }
    } finally {
        $ErrorActionPreference = $prevEap
    }
} finally {
    foreach ($v in @("GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0")) {
        if (Test-Path "Env:$v") { Remove-Item "Env:$v" }
    }
}

Write-Host ""
Write-Host "完成：https://github.com/$owner/$repo" -ForegroundColor Cyan
Write-Host "CI 约 3-6 分钟后产出 Release（exe + SHA256）。"
