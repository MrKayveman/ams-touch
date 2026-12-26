<?php
/* Host-only User Scripts manager. Observed plugin layout: 2025.06.21.
 * Own only an exact AMS-Touch wrapper; preserve all unrelated rows.
 */
function fail($message) { throw new RuntimeException($message); }
function read_optional($path) {
    clearstatcache(true,$path);
    if (is_link($path)) fail("Refusing symlink: ".$path);
    if (!file_exists($path)) return null;
    if (!is_file($path) || ($data = file_get_contents($path)) === false) fail("Cannot read ".$path);
    return $data;
}
function put_file($path, $data) {
    if (is_link($path)) fail("Refusing symlink: ".$path);
    if ($data === null) {
        if (file_exists($path) && !unlink($path)) fail("Cannot remove ".$path);
        return;
    }
    $tmp = tempnam(dirname($path), ".ams-follow-");
    if ($tmp === false) fail("Cannot stage ".$path);
    try {
        if (file_put_contents($tmp, $data) !== strlen($data) || !chmod($tmp, 0600) || !rename($tmp, $path))
            fail("Cannot replace ".$path);
    } finally { if (file_exists($tmp)) unlink($tmp); }
}
function decode_schedule($data) {
    if ($data === null) return [];
    $rows = json_decode($data, true, 512, JSON_THROW_ON_ERROR);
    if (!is_array($rows)) fail("Unexpected User Scripts schedule format");
    foreach ($rows as $key => $row) {
        if (!is_string($key) || !is_array($row) || ($row['script'] ?? null) !== $key) fail("Unexpected schedule row");
        foreach (['script','frequency','id','custom'] as $field)
            if (!isset($row[$field]) || !is_string($row[$field]) || preg_match('/[\r\n\x00]/', $row[$field]))
                fail("Unexpected schedule field");
    }
    return $rows;
}
function encode_schedule($rows) {
    return json_encode((object)$rows, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
}
function generated_cron($rows, $runner) {
    $lines = "";
    foreach ($rows as $row)
        if ($row['frequency'] === 'custom' && $row['custom'] !== '')
            $lines .= trim($row['custom'])." ".$runner." ".$row['script']." > /dev/null 2>&1\n";
    return $lines === "" ? null : "# Generated cron schedule for user.scripts\n".$lines."\n";
}
function cron_equivalent($a, $b) { return trim($a ?? '') === trim($b ?? ''); }
function valid_upstream($name) { return is_string($name) && preg_match('/^[a-zA-Z0-9][a-zA-Z0-9_.-]*$/D', $name); }
function wrapper($root,$name) {
    return "#!/bin/sh\n# AMS-Touch managed follower v1\ncd ".escapeshellarg($root)." || exit 1\nexec sh scripts/follow-bambu.sh ".escapeshellarg($name)."\n";
}
function identify_wrapper($text,$root) {
    if (!is_string($text)) return null;
    // Adopt only the exact known legacy format, or an exact managed wrapper.
    if (preg_match("/^exec sh scripts\/follow-bambu\.sh '([a-zA-Z0-9][a-zA-Z0-9_.-]*)'$/m",$text,$m)
        && $text === wrapper($root,$m[1])) return $m[1];
    if (preg_match('/^sh scripts\/follow-bambu\.sh ([a-zA-Z0-9][a-zA-Z0-9_.-]*)$/m',rtrim($text),$m)) {
        $legacy = "#!/bin/bash\ncd ".$root." || exit 1\nsh scripts/follow-bambu.sh ".$m[1];
        if (preg_match('~^[a-zA-Z0-9_./-]+$~D',$root) && rtrim($text,"\r\n") === $legacy) return $m[1];
    }
    return null;
}
function cadence($minutes) {
    if (!in_array($minutes,[1,2,3,4,5,6,10,12,15,20,30,60],true)) fail("Minutes must divide 60 (1–60)");
    return $minutes === 1 ? '* * * * *' : ($minutes === 60 ? '0 * * * *' : '*/'.$minutes.' * * * *');
}
function validate_docker($root,$name) {
    if (!valid_upstream($name)) fail("Invalid Bambu Studio container name");
    foreach (['AMS_RESTART_MODE','AMS_RESTART_POLICY','COMPOSE_PROJECT_NAME'] as $key)
        if (getenv($key)!==false) fail("Persist ".$key." in env.local rather than exporting it");
    $prefix = 'cd '.escapeshellarg($root).' && docker compose --env-file env.local ';
    exec($prefix.'config --environment 2>/dev/null',$env,$rc);
    if ($rc !== 0 || !in_array('AMS_RESTART_MODE=live',$env,true) || !in_array('AMS_RESTART_POLICY=no',$env,true))
        fail("Configure live mode with scripts/compose-up.sh before enabling the follower");
    exec($prefix.'ps -a -q ams-touch 2>/dev/null',$ids,$rc);
    if ($rc !== 0 || count($ids)!==1 || !preg_match('/^[a-fA-F0-9]{12,64}$/D',trim($ids[0])))
        fail("Cannot identify exactly one AMS-Touch Compose container");
    $fmt = '{{.Id}} {{.HostConfig.RestartPolicy.Name}} {{index .Config.Labels "com.docker.compose.service"}}';
    exec('docker inspect --type container --format '.escapeshellarg($fmt).' '.escapeshellarg(trim($ids[0])).' 2>/dev/null',$ams,$rc);
    if ($rc !== 0 || count($ams)!==1 || !preg_match('/^([a-fA-F0-9]{64}) no ams-touch$/D',trim($ams[0]),$m))
        fail("AMS-Touch container identity or restart policy is not verified");
    exec('docker inspect --type container --format '.escapeshellarg('{{.Id}}').' '.escapeshellarg($name).' 2>/dev/null',$up,$rc);
    if ($rc !== 0 || count($up)!==1 || !preg_match('/^[a-fA-F0-9]{64}$/D',trim($up[0])) || trim($up[0]) === $m[1])
        fail("Cannot verify a distinct Bambu Studio container");
}
function manage_follower($action,$root,$base,$runtime,$runner,$upstream,$minutes,$update,$validate) {
    if (!in_array($action,['install','status','enable','disable','uninstall'],true)) fail("Unknown action");
    if (!is_dir($base.'/scripts') || !is_file($runner) || !is_dir(dirname($runtime)))
        fail("Compatible installed Unraid User Scripts plugin required");
    if (is_link($base.'/scripts')) fail("Unexpected script directory symlink");
    $schedule = $base.'/schedule.json'; $cron = $base.'/customSchedule.cron';
    $marker = $root.'/.ams-follow.disabled'; $lockpath = $root.'/.ams-follow.lock';
    if (is_link($lockpath)) fail("Unexpected follower lock symlink");
    $lock = fopen($lockpath,'c');
    if ($lock === false || !flock($lock,LOCK_EX)) fail("Cannot acquire follower lock");
    try {
        $before = [];
        foreach ([$schedule,$runtime,$cron,$marker] as $path) $before[$path]=read_optional($path);
        $rows=decode_schedule($before[$schedule]);
        if ($before[$runtime]!==null && decode_schedule($before[$runtime])!=$rows)
            fail("Persistent/runtime schedules differ; apply them in User Scripts first");
        if (!cron_equivalent($before[$cron],generated_cron($rows,$runner)))
            fail("Custom cron does not match the persistent schedules; apply them in User Scripts first");
        $owned=[];
        foreach (glob($base.'/scripts/*/script') ?: [] as $path) {
            $body=read_optional($path); $name=identify_wrapper($body,$root);
            if ($name!==null) {
                if (is_link(dirname($path)) || !preg_match('/^[a-zA-Z0-9_. -]+$/D',basename(dirname($path)))) fail("Unexpected follower directory");
                $owned[$path]=$name;
            } elseif (strpos($body ?? '', 'follow-bambu.sh')!==false && strpos($body ?? '', $root)!==false)
                fail("An unrecognized follower for this project exists; inspect it before installing");
        }
        if (count($owned)>1) fail("Multiple followers for this project; refusing to guess");
        $path = $owned ? array_key_first($owned) : $base.'/scripts/AMSTouchFollower'.substr(hash('sha256',$root),0,12).'/script';
        $name = $owned ? $owned[$path] : null;
        $row = $rows[$path] ?? null;
        if ($action==='status') {
            if ($name===null) return "Follower not installed";
            $enabled=$row!==null && $row['frequency']==='custom' && $row['custom']!=='' && $before[$marker]===null;
            return "Follower: ".($enabled?'enabled':'disabled')."\nUpstream: ".$name."\nSchedule: ".($row['custom']??'not scheduled')."\nScript: ".$path;
        }
        if ($action==='uninstall' && $name===null) return "Follower not installed";
        if ($action!=='install' && ($name===null || $row===null)) fail("No recognized scheduled follower; install first");
        if ($action==='install') {
            if (!valid_upstream($upstream)) fail("Pass a valid Bambu Studio container name");
            if ($name!==null && $name!==$upstream) fail("Existing follower uses a different upstream; uninstall it explicitly first");
            if ($name===null && ($row!==null || file_exists(dirname($path)) || is_link(dirname($path))))
                fail("Managed script location already occupied; refusing to overwrite");
            $name=$upstream;
        }
        $active=in_array($action,['install','enable'],true);
        if ($active) $validate($root,$name);
        if ($action==='uninstall') unset($rows[$path]);
        else {
            $custom=$minutes!==null ? cadence($minutes) : (($row['custom']??'') ?: cadence(1));
            $rows[$path]=array_replace($row??[],['script'=>$path,'frequency'=>$active?'custom':'disabled',
                         'id'=>$row['id']??('schedule'.str_replace(' ','',basename(dirname($path)))),'custom'=>$custom]);
        }
        // Reject schedule edits observed after inspection; user must not edit
        // User Scripts concurrently, since its GUI does not share our lock.
        $before[$path]=read_optional($path);
        if ($owned && identify_wrapper($before[$path],$root)!==$name) fail("Follower changed concurrently; retry");
        if (!$owned && $before[$path]!==null) fail("Managed script location became occupied; retry");
        foreach ($before as $file=>$contents)
            if (read_optional($file)!==$contents) fail("Configuration changed concurrently; retry");
        $after=[$schedule=>encode_schedule($rows),$runtime=>encode_schedule($rows),
                $cron=>generated_cron($rows,$runner),
                $path=>$action==='uninstall'?null:($before[$path]??wrapper($root,$name))];
        $madeDir=false;
        try {
            put_file($marker,"disabled\n");
            if ($after[$path]!==null && !is_dir(dirname($path))) {
                if (!mkdir(dirname($path),0700)) fail("Cannot create managed script directory");
                $madeDir=true;
            }
            foreach ($after as $file=>$contents)
                if ($before[$file]!==$contents) put_file($file,$contents);
            $update();
            if ($active) put_file($marker,null);
        } catch (Throwable $error) {
            try {
                foreach ($before as $file=>$contents)
                    if ($file!==$marker && read_optional($file)!==$contents) put_file($file,$contents);
                $update();
                put_file($marker,$before[$marker]);
                if ($madeDir) @rmdir(dirname($path));
            } catch (Throwable $rollback) {
                // Fail closed if scheduler rollback cannot be verified.
                put_file($marker,"disabled\n");
                fail("Schedule update and rollback failed; follower remains disabled. Inspect User Scripts.");
            }
            throw $error;
        }
        if ($action==='uninstall') @rmdir(dirname($path)); // never delete unrelated metadata
        return "Follower ".($active?'enabled':($action==='uninstall'?'uninstalled':'disabled')).". No container was started or stopped.";
    } finally { flock($lock,LOCK_UN); fclose($lock); }
}
if (PHP_SAPI === 'cli' && !defined('AMS_TOUCH_FOLLOWER_LIBRARY_ONLY')) {
    try {
        $action=$argv[1]??'status';
        if (($action==='install' && (count($argv)<3 || count($argv)>4)) || ($action!=='install' && count($argv)>2))
            fail('Usage: manage-follower.sh install BAMBU_CONTAINER [MINUTES] | status | disable | enable | uninstall');
        $minutes=null;
        if (isset($argv[3])) {
            if (!preg_match('/^[0-9]{1,2}$/D',$argv[3])) fail("Invalid interval");
            $minutes=(int)$argv[3];
        }
        $root=realpath(__DIR__.'/..');
        $update=function() {
            exec('/usr/local/sbin/update_cron >/dev/null 2>&1',$output,$rc);
            if ($rc!==0) fail("Unraid cron update failed");
        };
        echo manage_follower($action,$root,'/boot/config/plugins/user.scripts','/tmp/user.scripts/schedule.json',
           '/usr/local/emhttp/plugins/user.scripts/startCustom.php',$argv[2]??null,$minutes,$update,'validate_docker')."\n";
    } catch (Throwable $error) { fwrite(STDERR,"AMS-Touch follower: ".$error->getMessage()."\n"); exit(1); }
}
