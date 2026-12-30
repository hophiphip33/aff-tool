# App Video AI - chuong trinh dua video len app.
# Chi DOC file trong thu muc nguon, khong bao gio sua, doi cho hay xoa file goc.
param(
  [string]$Nguon = "$env:USERPROFILE\Downloads\video ai",
  [string]$MayChu = 'https://app-video-ai.pages.dev',
  [string]$DuLieu = $PSScriptRoot,
  [int]$Nghi = 20,
  [string]$KhoaThu,       # chi dung khi chay thu tren may
  [int]$SoVong = 0        # 0 = chay mai
)
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$utf8 = New-Object Text.UTF8Encoding($false)
$fSo = Join-Path $DuLieu 'da-gui.json'
$fNhatKy = Join-Path $DuLieu 'nhat-ky.log'

function Write-NhatKy([string]$s) {
  if ((Test-Path -LiteralPath $fNhatKy) -and (Get-Item -LiteralPath $fNhatKy).Length -gt 1MB) { Move-Item -LiteralPath $fNhatKy "$fNhatKy.cu" -Force }
  [IO.File]::AppendAllText($fNhatKy, "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $s`r`n", $utf8)
}

# Moi thu muc du lieu chi mot ban chay
$ten = 'AppVideoAI-' + ($DuLieu.ToLower() -replace '[^a-z0-9]', '-')
$khoaChay = New-Object Threading.Mutex($false, $ten)
try { if (-not $khoaChay.WaitOne(0)) { exit 0 } } catch [Threading.AbandonedMutexException] { }
try { (Get-Process -Id $PID).PriorityClass = 'BelowNormal' } catch { }

if ($KhoaThu) { $khoa = $KhoaThu }
else {
  $bi = ConvertTo-SecureString ([IO.File]::ReadAllText((Join-Path $DuLieu 'khoa.txt')).Trim())
  $khoa = (New-Object Net.NetworkCredential('', $bi)).Password
}

Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System; using System.Drawing; using System.Drawing.Imaging; using System.IO; using System.Runtime.InteropServices;
public static class AnhNho {
  [ComImport, Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IFactory { [PreserveSig] int GetImage(SIZE s, int flags, out IntPtr h); }
  [StructLayout(LayoutKind.Sequential)] struct SIZE { public int x, y; }
  [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
  static extern void SHCreateItemFromParsingName(string p, IntPtr b, [In] ref Guid g, [MarshalAs(UnmanagedType.Interface)] out IFactory f);
  [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr h);
  public static byte[] Lay(string p) {
    Guid g = typeof(IFactory).GUID; IFactory f; SHCreateItemFromParsingName(p, IntPtr.Zero, ref g, out f);
    IntPtr h; int r = f.GetImage(new SIZE { x = 480, y = 480 }, 8, out h);   // 8 = chi lay anh that, khong lay bieu tuong
    if (r != 0) Marshal.ThrowExceptionForHR(r);
    try { using (var b = Image.FromHbitmap(h)) using (var m = new MemoryStream()) {
      ImageCodecInfo j = null; foreach (var c in ImageCodecInfo.GetImageEncoders()) if (c.MimeType == "image/jpeg") j = c;
      var e = new EncoderParameters(1); e.Param[0] = new EncoderParameter(Encoder.Quality, 80L);
      b.Save(m, j, e); return m.ToArray(); } }
    finally { DeleteObject(h); Marshal.ReleaseComObject(f); }
  }
}
'@

function Invoke-May([string]$duong, [string]$kieu, [byte[]]$than, [int]$dai = $than.Length) {
  $r = [Net.HttpWebRequest]::Create("$MayChu/api/gui/$duong")
  $r.Method = $kieu; $r.Timeout = 180000; $r.ReadWriteTimeout = 180000
  $r.UserAgent = 'AppVideoAI-Windows'; $r.ContentType = 'application/octet-stream'; $r.Headers.Add('x-khoa-gui', $khoa)
  $r.AllowAutoRedirect = $false; $r.ContentLength = $dai; $r.ServicePoint.Expect100Continue = $false
  try {
    $s = $r.GetRequestStream(); try { $s.Write($than, 0, $dai) } finally { $s.Close() }
    $p = $r.GetResponse()
  } catch {
    $w = $_.Exception; while ($w -and $w -isnot [Net.WebException]) { $w = $w.InnerException }
    if ($w -and $w.Response) {
      $t = (New-Object IO.StreamReader($w.Response.GetResponseStream(), $utf8)).ReadToEnd(); $w.Response.Close()
      $chu = $null; try { $chu = ($t | ConvertFrom-Json).loi } catch { }
      if ($chu) { throw $chu }
    }
    if ($w) { throw 'Khong noi duoc voi may chu' } else { throw }
  }
  try { (New-Object IO.StreamReader($p.GetResponseStream(), $utf8)).ReadToEnd() | ConvertFrom-Json } finally { $p.Close() }
}
function ConvertTo-Than($o) { , $utf8.GetBytes((ConvertTo-Json $o -Compress)) }

# So ghi nho: ma bam noi dung -> ten file. Bam giong nhau thi khong gui lai, ke ca khi da xoa tren app.
$so = @{}; $lanDau = -not (Test-Path -LiteralPath $fSo)
if (-not $lanDau) {
  # So hong thi dung han, khong doan: doan sai se gui lai ca loat video cu.
  $doc = [IO.File]::ReadAllText($fSo, $utf8) | ConvertFrom-Json
  foreach ($x in $doc.PSObject.Properties) { $so[$x.Name] = $x.Value }
}
function Save-So {
  [IO.File]::WriteAllText("$fSo.moi", (ConvertTo-Json $so -Compress), $utf8)
  if (Test-Path -LiteralPath $fSo) { [IO.File]::Replace("$fSo.moi", $fSo, "$fSo.cu") } else { [IO.File]::Move("$fSo.moi", $fSo) }
}
function Get-Bam($duong) {
  $f = [IO.File]::Open($duong, 'Open', 'Read', 'Read')   # dang co chuong trinh ghi thi loi, cho vong sau
  try { $h = [Security.Cryptography.SHA256]::Create(); ([BitConverter]::ToString($h.ComputeHash($f)) -replace '-', '').ToLower() } finally { $f.Close() }
}
function Get-Video { @(Get-ChildItem -LiteralPath $Nguon -File -ErrorAction Stop | Where-Object { $_.Extension -match '^\.(mp4|mov|m4v)$' } | Sort-Object LastWriteTime) }

function Send-Video($f, $bam) {
  $dau = Invoke-May 'bat-dau' 'POST' (ConvertTo-Than @{ bam = $bam; tenFile = $f.Name; dungLuong = $f.Length })
  if ($dau.daCo) { return 'da co tren app' }
  $dem = New-Object byte[] (5MB)
  $s = [IO.File]::Open($f.FullName, 'Open', 'Read', 'Read')
  try {
    if ($s.Length -ne $f.Length) { throw 'File dang thay doi' }
    for ($i = 0; $i -lt $dau.soDoan; $i++) {
      $co = 0
      while ($co -lt $dem.Length -and ($n = $s.Read($dem, $co, $dem.Length - $co)) -gt 0) { $co += $n }
      for ($lan = 1; ; $lan++) {
        try { $null = Invoke-May "doan/$($dau.id)/$i" 'PUT' $dem $co; break }
        catch { if ($lan -ge 3) { throw }; Start-Sleep -Seconds (2 * $lan) }
      }
    }
  } finally { $s.Close() }
  try { $null = Invoke-May "anh/$($dau.id)" 'PUT' ([AnhNho]::Lay($f.FullName)) } catch { Write-NhatKy "Khong lay duoc anh nho: $($f.Name): $($_.Exception.Message)" }
  $null = Invoke-May "xong/$($dau.id)" 'POST' (ConvertTo-Than @{})
  'da len app'
}

Write-NhatKy "Bat dau. Thu muc: $Nguon"
if ($lanDau) {
  foreach ($f in (Get-Video)) { $so[(Get-Bam $f.FullName)] = $f.Name; Write-NhatKy "Lan dau bat, bo qua file co san: $($f.Name)" }
  Save-So
}

$thay = @{}      # duong dan -> dau hieu lan quet truoc
$xongRoi = @{}   # duong dan|co|gio -> khong can bam lai
$cho = @{}       # duong dan -> gio duoc thu lai, so lan hong
$loiNay = @{}; $nhipCuoi = [DateTime]::MinValue; $nhipCu = ''
for ($vong = 1; $SoVong -eq 0 -or $vong -le $SoVong; $vong++) {
  try {
    $ds = Get-Video
    $con = @{}
    foreach ($f in $ds) {
      $p = $f.FullName; $dau = "$p|$($f.Length)|$($f.LastWriteTimeUtc.Ticks)"; $con[$p] = 1
      if ($xongRoi[$dau]) { continue }
      # Cho file chep xong: kich thuoc va gio sua dung yen qua hai lan quet
      if ($thay[$p] -ne $dau -or $f.Length -eq 0) { $thay[$p] = $dau; continue }
      if ($cho[$p] -and (Get-Date) -lt $cho[$p].luc) { continue }
      try {
        $bam = Get-Bam $p
        if (-not $so.ContainsKey($bam)) {
          $kq = Send-Video $f $bam
          $so[$bam] = $f.Name; Save-So
          Write-NhatKy "$($f.Name): $kq"
        }
        $xongRoi[$dau] = 1; $cho.Remove($p); $loiNay.Remove($p)
      } catch {
        $lan = 1 + $(if ($cho[$p]) { $cho[$p].lan } else { 0 })
        $cho[$p] = @{ lan = $lan; luc = (Get-Date).AddSeconds([Math]::Min(900, 15 * [Math]::Pow(2, $lan))) }
        $loiNay[$p] = "$($f.Name): $($_.Exception.Message)"
        Write-NhatKy "LOI lan $lan $($loiNay[$p])"
      }
    }
    foreach ($p in @($loiNay.Keys)) { if (-not $con[$p]) { $loiNay.Remove($p); $cho.Remove($p) } }
    $loiThuMuc = $null
  } catch { $loiThuMuc = "Khong doc duoc thu muc video ai: $($_.Exception.Message)"; Write-NhatKy $loiThuMuc }

  # Bao cho app biet may Windows con chay, kem file nao dang loi
  $ds2 = @(@($loiNay.Values) + @($loiThuMuc) | Where-Object { $_ })
  $nay = $ds2 -join '|'
  if ($nay -ne $nhipCu -or ((Get-Date) - $nhipCuoi).TotalMinutes -ge 5) {
    try { $null = Invoke-May 'nhip' 'POST' (ConvertTo-Than @{ loi = $ds2 }); $nhipCuoi = Get-Date; $nhipCu = $nay } catch { }
  }
  Start-Sleep -Seconds $Nghi
}
