
## 2026-12-22 21:55 - cicapps platform installer: plugin dir APP (G2) + HDD supervisor/sshd
- Target:      /mnt/EFS_RO/Hmi/data/ro/Plugins/APP (fs0p3, new dir + CicApps.manifest/.xml/.so); /mnt/hbuser/cicapps, /mnt/hbuser/openssh (HDD)
- Class:       PERSISTENT+ (G2) / PERSISTENT (HDD)
- Action:      cic car install: ksh /mnt/hbuser/cicapps-stage/install.sh  (log: /mnt/hbuser/cicapps-stage/install-1797976483.log)
- Backup:      on the Mac: private/backups/cic-20261222-215330 (FTP GET of the whole Plugins tree; every live file's size + FNV-1a 64 equal to it right before the window)
- Rollback:    cic car uninstall  (G2 window: mount -uw; rm the 3 files + the dir; sync; mount -ur); if the HMI does not come up: cic car rescue
- Verified:    ksh /mnt/hbuser/cicapps-stage/verify.sh (static now; --runtime after the reboot: HMI up, cicsup up, sshd listening)
