<?php
// Work for recognize_backend, for recognize.sh: recognize-work.php <seconds after which a task counts as hung> [requeue]
// Prints: <files not in a task yet> <tasks waiting> <tasks running, not hung> <unix time the last task ended>
// With requeue it only puts those running tasks back in line.
require '/var/www/html/lib/base.php';

use OCP\IDBConnection;
use OCP\Server;
use OCP\TaskProcessing\IManager;
use OCP\TaskProcessing\Task;

$db = Server::get(IDBConnection::class);
$ours = "FROM *PREFIX*taskprocessing_tasks WHERE app_id = 'recognize'"
    . " AND type IN ('recognize:image:classification', 'recognize:image:facerecognition')";
$running = "$ours AND status = " . Task::STATUS_RUNNING . ' AND started_at > ' . (time() - (int)$argv[1]);
$count = fn (string $sql): int => (int)$db->executeQuery($sql)->fetchOne();

if (($argv[2] ?? '') === 'requeue') {
    $manager = Server::get(IManager::class);
    foreach ($db->executeQuery("SELECT id $running")->fetchAll() as $row) {
        $manager->setTaskStatus($manager->getTask((int)$row['id']), Task::STATUS_SCHEDULED);
    }
    exit;
}

$tasks = $count("SELECT count(*) $ours AND status = " . Task::STATUS_SCHEDULED);
$ended = $count("SELECT coalesce(max(ended_at), 0) $ours");
$queued = 0;
foreach (['imagenet', 'faces'] as $model) {
    $queued += $count("SELECT count(*) FROM *PREFIX*recognize_queue_$model");
}
echo "$queued $tasks {$count("SELECT count(*) $running")} $ended\n";
