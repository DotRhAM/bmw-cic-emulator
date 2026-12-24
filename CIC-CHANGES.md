
## 2026-12-22 21:55 - cicapps platform installer: plugin dir APP (G2) + HDD supervisor/sshd
- Target:      /mnt/EFS_RO/Hmi/data/ro/Plugins/APP (fs0p3, new dir + CicApps.manifest/.xml/.so); /mnt/hbuser/cicapps, /mnt/hbuser/openssh (HDD)
- Class:       PERSISTENT+ (G2) / PERSISTENT (HDD)
- Action:      cic car install: ksh /mnt/hbuser/cicapps-stage/install.sh  (log: /mnt/hbuser/cicapps-stage/install-1797976483.log)
- Backup:      on the Mac: private/backups/cic-20261222-215330 (FTP GET of the whole Plugins tree; every live file's size + FNV-1a 64 equal to it right before the window)
- Rollback:    cic car uninstall  (G2 window: mount -uw; rm the 3 files + the dir; sync; mount -ur); if the HMI does not come up: cic car rescue
- Verified:    ksh /mnt/hbuser/cicapps-stage/verify.sh (static now; --runtime after the reboot: HMI up, cicsup up, sshd listening)

## 2026-12-23 03:18 - cicapps uninstall: plugin dir APP removed from the flash
- Target:      /mnt/EFS_RO/Hmi/data/ro/Plugins/APP (fs0p3)
- Class:       PERSISTENT+ (flash) / PERSISTENT (hard disk)
- Action:      cic car uninstall: ksh /mnt/hbuser/cicapps-stage/uninstall.sh  (log: /mnt/hbuser/cicapps-stage/uninstall-1797995817.log)
- Backup:      on the Mac: private/backups/cic-20261223-031611 (checked against the live tree right before the window)
- Rollback:    cic car install
- Verified:    after the reboot: HMI up, no APP in the plugin scan, no cicsup/sshd process

## 2026-12-23 03:18 - cicapps platform installer: plugin dir APP on the flash + supervisor/sshd on the hard disk
- Target:      /mnt/EFS_RO/Hmi/data/ro/Plugins/APP (fs0p3, new dir + CicApps.manifest/.xml/.so); /mnt/hbuser/cicapps, /mnt/hbuser/openssh (HDD)
- Class:       PERSISTENT+ (flash) / PERSISTENT (hard disk)
- Action:      cic car install: ksh /mnt/hbuser/cicapps-stage/install.sh  (log: /mnt/hbuser/cicapps-stage/install-1797995823.log)
- Backup:      on the Mac: private/backups/cic-20261223-031611 (FTP GET of the whole Plugins tree; every live file's size + FNV-1a 64 equal to it right before the window)
- Rollback:    cic car uninstall  (flash window: mount -uw; rm the 3 files + the dir; sync; mount -ur); if the HMI does not come up: cic car rescue
- Verified:    ksh /mnt/hbuser/cicapps-stage/verify.sh (static now; --runtime after the reboot: HMI up, cicsup up, sshd listening)
- After the restart: HMI up, supervisor, sshd and the three apps up (logs, 2026-12-23 03:23)

## 2026-12-23 17:07 - cicapps uninstall: plugin dir APP removed from the flash
- Target:      /mnt/EFS_RO/Hmi/data/ro/Plugins/APP (fs0p3)
- Class:       PERSISTENT+ (flash) / PERSISTENT (hard disk)
- Action:      cic car uninstall: ksh /mnt/hbuser/cicapps-stage/uninstall.sh  (log: /mnt/hbuser/cicapps-stage/uninstall-1798045603.log)
- Backup:      on the Mac: private/backups/cic-20261223-170623 (checked against the live tree right before the window)
- Rollback:    cic car install
- Verified:    after the reboot: HMI up, no APP in the plugin scan, no cicsup/sshd process

## 2026-12-23 17:07 - cicapps platform installer: plugin dir APP on the flash + supervisor/sshd on the hard disk
- Target:      /mnt/EFS_RO/Hmi/data/ro/Plugins/APP (fs0p3, new dir + CicApps.manifest/.xml/.so); /mnt/hbuser/cicapps, /mnt/hbuser/openssh (HDD)
- Class:       PERSISTENT+ (flash) / PERSISTENT (hard disk)
- Action:      cic car install: ksh /mnt/hbuser/cicapps-stage/install.sh  (log: /mnt/hbuser/cicapps-stage/install-1798045609.log)
- Backup:      on the Mac: private/backups/cic-20261223-170623 (FTP GET of the whole Plugins tree; every live file's size + FNV-1a 64 equal to it right before the window)
- Rollback:    cic car uninstall  (flash window: mount -uw; rm the 3 files + the dir; sync; mount -ur); if the HMI does not come up: cic car rescue
- Verified:    ksh /mnt/hbuser/cicapps-stage/verify.sh (static now; --runtime after the reboot: HMI up, cicsup up, sshd listening)
- After the restart: platform 1.2.0 (installer id db1273ac7124) runs; calls during Android Auto and the assistant with the car's microphone work (user, 2026-12-24)
