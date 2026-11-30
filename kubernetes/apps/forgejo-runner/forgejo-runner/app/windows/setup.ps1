# First logon: enable the inbox OpenSSH server (its OpenSSH-Server-In-TCP firewall rule ships enabled) with
# key auth, then power off so the disk becomes the golden image. build-golden fills in the key.
Start-Transcript C:\setup.log
Set-Service sshd -StartupType Automatic
Start-Service sshd
Set-Content -Path C:\ProgramData\ssh\administrators_authorized_keys -Value '@SSH_PUBKEY@' -Encoding ascii
icacls C:\ProgramData\ssh\administrators_authorized_keys /inheritance:r /grant 'Administrators:F' /grant 'SYSTEM:F'
# Setup keeps a copy of the answer file, with the plaintext admin password.
Remove-Item -Force -ErrorAction SilentlyContinue C:\Windows\Panther\unattend.xml, C:\Windows\Panther\Unattend\unattend.xml
Stop-Transcript
Stop-Computer -Force
