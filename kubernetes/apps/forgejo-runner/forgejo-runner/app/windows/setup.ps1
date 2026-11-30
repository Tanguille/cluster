# First logon: enable the inbox OpenSSH server with key auth, then power off so the disk becomes the
# golden image. build-golden fills in the key; the VM has no network, so nothing is downloaded.
Start-Transcript C:\setup.log
if (-not (Get-Service sshd -ErrorAction SilentlyContinue)) { Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0 }
Set-Service sshd -StartupType Automatic
Start-Service sshd
New-NetFirewallRule -Name sshd -DisplayName sshd -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22 -Profile Any
Set-Content -Path C:\ProgramData\ssh\administrators_authorized_keys -Value '@SSH_PUBKEY@' -Encoding ascii
icacls C:\ProgramData\ssh\administrators_authorized_keys /inheritance:r /grant 'Administrators:F' /grant 'SYSTEM:F'
# Setup keeps a copy of the answer file, with the plaintext admin password.
Remove-Item -Force -ErrorAction SilentlyContinue C:\Windows\Panther\unattend.xml, C:\Windows\Panther\Unattend\unattend.xml
Stop-Transcript
Stop-Computer -Force
