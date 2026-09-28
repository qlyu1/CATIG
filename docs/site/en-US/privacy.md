# Privacy and data use

How task data is used, accessed and retained.

## Data use and access

Gene lists, input files and design parameters are used to process tasks and return results. An email address is optional and used only for task outcome notifications. Do not upload personally identifying or sensitive clinical information.

Task lists are not publicly displayed. An authorized link grants access to view, download and delete the corresponding task. Do not publish links containing access tokens or share them with untrusted recipients. Administrators can view task status and parameters in the management interface for operational maintenance.

Tasks explicitly reviewed and published by an administrator as examples are an exception: their project names, genes, design configuration and results can be viewed and downloaded through Help. Notification emails, internal logs and access credentials remain private. Viewing an example does not add it to the visitor's local task history.

## Retention and cleanup

- Task data: ended tasks become eligible for cleanup when their last update is more than 30 days old.
- Cleanup: expired task records, associated notification records and result files are automatically removed daily, by default at 02:00 Beijing time (UTC+8). Administrators can adjust the time. On recovery, a missed cleanup runs if today's scheduled time has passed and cleanup has not yet run; failed file removal is retried during subsequent daily cleanups.
- Logs and backups: logs stored with a task are removed with it. Production container logs rotate at 10 MB per file, with up to 3 files per container. Administrative audit records and manual backups have no configured time-based automatic deletion.
- Storage: the task database and results are stored in the deployment server's data directory.
- Public examples: retained without expiry while published. Normal retention rules resume after unpublishing; expired tasks may be removed during the next cleanup.

## Third-party services and browser storage

This application does not use third-party or tracking cookies. Administrator sign-in uses necessary session and request-verification cookies. Drafts, task records, access credentials and interface preferences are stored locally in the browser; clearing browser data or removing only a local record does not delete server-side tasks.

Task notifications use NetEase 163 Mail. If you provide a notification email address, this service processes the recipient address, task name, task ID, status and authorized access link when sending the message.

## Delete a task

Choose “Delete task” in the task list and confirm to remove an ended task and its results without contacting an administrator. Cancel queued or running tasks and wait for them to end before deleting. Access links stop working after deletion; downloaded files, sent emails and independent backups are not affected.

If you have lost access credentials or encounter a deletion problem, use [Contact](/contact) and provide the task ID. Email: [qlyu@cqu.edu.cn](mailto:qlyu@cqu.edu.cn). Do not send access tokens or sensitive data.

A public example must be unpublished by an administrator before deletion. Unpublishing does not remove previously downloaded files.
