param(
    [Parameter(Mandatory)][string]$SmaliTools,
    [Parameter(Mandatory)][string]$Output,
    [string]$Sdk = "$env:LOCALAPPDATA/Android/Sdk",
    [string]$BuildTools = '37.0.0'
)

$ErrorActionPreference = 'Stop'
$jar = Join-Path $PSScriptRoot '../pencil-bond.jar'
$tools = (Resolve-Path -LiteralPath $SmaliTools).Path
$destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)
$android = Join-Path $Sdk 'platforms/android-36/android.jar'
$original = 'FD4909862AD484864893649725D9149E0D8D56954D8CA5B93EEC0138D9C2F6DA'
if ((Get-FileHash -LiteralPath $jar).Hash -ne $original) { throw 'Unexpected PencilBond input JAR' }

function Invoke-Tool([string]$Tool, [string[]]$Arguments) {
    & $Tool @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Tool exited with $LASTEXITCODE" }
}

$temp = (Resolve-Path -LiteralPath ([IO.Path]::GetTempPath())).Path.TrimEnd('\')
$work = (New-Item -ItemType Directory -Path (Join-Path $temp "pencil-official-$([guid]::NewGuid())")).FullName
try {
    New-Item -ItemType Directory -Path "$work/classes", "$work/dex" | Out-Null
    Invoke-Tool 'java' @('-cp',"$tools/*",'org.jf.baksmali.Main','disassemble',"$jar/classes.dex",'-o',"$work/smali")
    $dispatch = "$work/smali/PencilBond.smali"
    $code = [IO.File]::ReadAllText($dispatch).Replace("`r", '')
    $originalDispatch = "    :cond_16f`n    const-string v1, " + '"serve"'
    if (($code.Split([string[]]@($originalDispatch), [StringSplitOptions]::None)).Length -ne 2) {
        throw 'Unexpected PencilBond command dispatch'
    }
    $batteryDispatch = @'
    :cond_16f
    const-string v1, "battery"

    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v1

    if-eqz v1, :other_command

    invoke-static {v3, v7, p0}, LPencilBattery;->read(Landroid/content/Context;Landroid/bluetooth/BluetoothDevice;[Ljava/lang/String;)I

    move-result v0

    return v0

    :other_command
    const-string v1, "serve"
'@
    [IO.File]::WriteAllText($dispatch, $code.Replace($originalDispatch, $batteryDispatch.Replace("`r", '')))
    Invoke-Tool 'javac' @('--release','11','-cp',$android,'-d',"$work/classes","$PSScriptRoot/PencilBattery.java")
    Invoke-Tool "$Sdk/build-tools/$BuildTools/d8.bat" @('--min-api','33','--lib',$android,'--output',"$work/dex","$work/classes/PencilBattery.class")
    Invoke-Tool 'java' @('-cp',"$tools/*",'org.jf.baksmali.Main','disassemble',"$work/dex/classes.dex",'-o',"$work/smali")
    Invoke-Tool 'java' @('-cp',"$tools/*",'org.jf.smali.Main','assemble',"$work/smali",'-o',"$work/classes.dex")
    Invoke-Tool 'jar' @('cf',$destination,'-C',$work,'classes.dex')
} finally {
    $resolved = (Resolve-Path -LiteralPath $work).Path
    if ((Split-Path -Parent $resolved) -eq $temp -and (Split-Path -Leaf $resolved) -match '^pencil-official-[\da-f-]{36}$') {
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}
