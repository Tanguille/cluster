# First logon: enable the inbox OpenSSH server with key auth, then power off so the disk becomes the
# golden image. build-golden fills in the key.
Start-Transcript C:\setup.log
Set-Service sshd -StartupType Automatic
Start-Service sshd
# The inbox OpenSSH-Server-In-TCP rule does not cover the Public profile QEMU's user network gets.
New-NetFirewallRule -Name sshd-any -DisplayName 'OpenSSH Server (any profile)' -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22 -Profile Any
Set-Content -Path C:\ProgramData\ssh\administrators_authorized_keys -Value '@SSH_PUBKEY@' -Encoding ascii
icacls C:\ProgramData\ssh\administrators_authorized_keys /inheritance:r /grant 'Administrators:F' /grant 'SYSTEM:F'
# Activate the evaluation now: unactivated, it only has a 10-day grace period, and jobs boot it offline.
cscript //nologo C:\Windows\System32\slmgr.vbs /ato
# Setup keeps a copy of the answer file, with the plaintext admin password.
Remove-Item -Force -ErrorAction SilentlyContinue C:\Windows\Panther\unattend.xml, C:\Windows\Panther\Unattend\unattend.xml
Stop-Transcript
Stop-Computer -Force
