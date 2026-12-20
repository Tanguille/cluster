<?php
// Prints how much recognize_backend still has to do: files in recognize's queues plus its tasks that wait or run.
// A task still "running" an hour after its last update lost its worker and does not count. Nextcloud fails those
// itself once it ships FailStuckTasksBackgroundJob (in stable35, not in 35.0.4): drop the last_updated clause then.
require '/var/www/html/lib/base.php';

echo (int)OCP\Server::get(OCP\IDBConnection::class)->executeQuery(
    'SELECT (SELECT count(*) FROM *PREFIX*recognize_queue_imagenet) + (SELECT count(*) FROM *PREFIX*recognize_queue_faces)'
    . " + (SELECT count(*) FROM *PREFIX*taskprocessing_tasks WHERE app_id = 'recognize'"
    . ' AND (status = 1 OR (status = 2 AND last_updated > ' . (time() - 3600) . ')))'
)->fetchOne(), "\n";
