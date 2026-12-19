<?php
// Work for recognize_backend, for recognize.sh. `requeue` first puts running tasks back in line.
// Prints: <files waiting> <tasks waiting> <tasks running, started under 30 min ago> <unix time the last task ended>
require '/var/www/html/lib/base.php';

use OCP\IDBConnection;
use OCP\Server;
use OCP\TaskProcessing\IManager;
use OCP\TaskProcessing\Task;

$db = Server::get(IDBConnection::class);
$ours = "FROM *PREFIX*taskprocessing_tasks WHERE app_id = 'recognize'"
    . " AND type IN ('recognize:image:classification', 'recognize:image:facerecognition')";
$count = fn (string $sql): int => (int)$db->executeQuery($sql)->fetchOne();

if (($argv[1] ?? '') === 'requeue') {
    $manager = Server::get(IManager::class);
    foreach ($db->executeQuery("SELECT id $ours AND status = " . Task::STATUS_RUNNING . ' AND started_at > ' . (time() - 1800))->fetchAll() as $row) {
        $manager->setTaskStatus($manager->getTask((int)$row['id']), Task::STATUS_SCHEDULED);
    }
}

$tasks = $count("SELECT count(*) $ours AND status = " . Task::STATUS_SCHEDULED);
$running = $count("SELECT count(*) $ours AND status = " . Task::STATUS_RUNNING . ' AND started_at > ' . (time() - 1800));
$ended = $count("SELECT coalesce(max(ended_at), 0) $ours");
// Files leave these queues once a task (up to 256 files) holds them.
$files = 256 * $tasks;
foreach (['imagenet', 'faces'] as $model) {
    $files += $count("SELECT count(*) FROM *PREFIX*recognize_queue_$model");
}
echo "$files $tasks $running $ended\n";
