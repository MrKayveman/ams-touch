<?php
// Standalone PHP CLI regression suite. Uses only temporary files and mocked
// Docker validation/update_cron. Never accesses Unraid or starts containers.
define('AMS_TOUCH_FOLLOWER_LIBRARY_ONLY', true);
require __DIR__.'/../scripts/manage-follower.php';
function check($ok,$label) { if (!$ok) throw new RuntimeException("FAIL: ".$label); echo "OK: ".$label."\n"; }
function rejects($fn,$label) {
    try { $fn(); } catch (RuntimeException $e) { check(true,$label); return; }
    check(false,$label);
}
function remove_tree($path) {
    if (is_dir($path) && !is_link($path)) {
        foreach (scandir($path) as $name) if ($name!=='.' && $name!=='..') remove_tree($path.'/'.$name);
        rmdir($path);
    } else unlink($path);
}
$dir=sys_get_temp_dir().'/ams-follow-test-'.bin2hex(random_bytes(8));
mkdir($dir,0700); $root=$dir.'/project'; $base=$dir.'/plugin'; $runtime=$dir.'/runtime/schedule.json'; $runner=$dir.'/startCustom.php';
mkdir($root); mkdir($base.'/scripts',0700,true); mkdir(dirname($runtime)); touch($runner);
$legacy=$base.'/scripts/AMS-Touch auto follows BambuStudio Status/script';
$other=$base.'/scripts/Other/script'; mkdir(dirname($legacy)); mkdir(dirname($other));
$legacyBody="#!/bin/bash\ncd ".$root." || exit 1\nsh scripts/follow-bambu.sh bambustudio";
file_put_contents($legacy,$legacyBody); file_put_contents($other,'unrelated');
$unrelated=['script'=>$other,'frequency'=>'custom','id'=>'scheduleOther','custom'=>'5 * * * *'];
$rows=[$legacy=>['script'=>$legacy,'frequency'=>'custom','id'=>'scheduleAMS-TouchautofollowsBambuStudioStatus','custom'=>'* * * * *'],$other=>$unrelated];
$schedule=$base.'/schedule.json'; $cron=$base.'/customSchedule.cron'; $marker=$root.'/.ams-follow.disabled';
file_put_contents($schedule,encode_schedule($rows)); file_put_contents($runtime,encode_schedule($rows)); file_put_contents($cron,generated_cron($rows,$runner));
$updates=0; $checks=0;
$update=function() use (&$updates) {$updates++;};
$validate=function($project,$upstream) use (&$checks,$root) { if ($project!==$root || $upstream!=='bambustudio') fail('Unexpected validation arguments'); $checks++; };
$manage=function($action,$name=null,$minutes=null,$updater=null,$validator=null) use ($root,$base,$runtime,$runner,$update,$validate) {
    return manage_follower($action,$root,$base,$runtime,$runner,$name,$minutes,$updater??$update,$validator??$validate);
};
try {
    check(strpos($manage('status'),'enabled')!==false,'recognizes existing live follower');
    $manage('install','bambustudio');
    check(file_get_contents($legacy)===$legacyBody && count(decode_schedule(file_get_contents($schedule)))===2,'adopts legacy without duplicate or rewriting script');
    $manage('install','bambustudio',5);
    check(decode_schedule(file_get_contents($schedule))[$legacy]['custom']==='*/5 * * * *','updates interval');
    check(decode_schedule(file_get_contents($schedule))[$other]===$unrelated,'preserves unrelated rows');
    check(strpos(file_get_contents($cron),'5 * * * * '.$runner.' '.$other)!==false,'preserves unrelated custom cron line');
    $manage('disable');
    check(file_exists($marker) && decode_schedule(file_get_contents($schedule))[$legacy]['frequency']==='disabled' && strpos(file_get_contents($cron),$legacy)===false,'disable persists and suppresses queued follower');
    $manage('enable');
    check(!file_exists($marker) && decode_schedule(file_get_contents($schedule))[$legacy]['custom']==='*/5 * * * *','enable restores interval and clears marker');
    $before=file_get_contents($schedule); $oldCron=file_get_contents($cron); $oldRun=file_get_contents($runtime);
    rejects(function() use ($manage) {$manage('install','different');},'different upstream refused');
    rejects(function() use ($manage) {$manage('install','bambustudio',7);},'unsupported cadence refused');
    rejects(function() use ($manage) {$manage('install','bambustudio',null,null,function(){fail('Docker unavailable');});},'Docker verification failure refuses writes');
    check(file_get_contents($schedule)===$before,'failed validation preserves settings');
    $attempts=0;
    rejects(function() use ($manage,&$attempts) {$manage('disable',null,null,function() use (&$attempts) {if (++$attempts===1) fail('update_cron failed');});},'cron update failure rolls back');
    check(file_get_contents($schedule)===$before && file_get_contents($cron)===$oldCron && file_get_contents($runtime)===$oldRun && !file_exists($marker),'rollback restores schedule, cron, runtime and marker');
    file_put_contents($runtime,'{}');
    rejects(function() use ($manage) {$manage('disable');},'runtime divergence refused');
    file_put_contents($runtime,$oldRun);
    file_put_contents($cron,$oldCron."# unexpected entry\n");
    rejects(function() use ($manage) {$manage('disable');},'unrecognized cron modifications refused');
    file_put_contents($cron,$oldCron);
    $dup=$base.'/scripts/Duplicate/script'; mkdir(dirname($dup)); file_put_contents($dup,$legacyBody);
    rejects(function() use ($manage) {$manage('install','bambustudio');},'duplicate followers refused');
    unlink($dup); rmdir(dirname($dup));
    $manage('uninstall');
    check(!file_exists($legacy) && file_exists($marker) && decode_schedule(file_get_contents($schedule))===[$other=>$unrelated] && file_get_contents($other)==='unrelated','uninstall removes only own script and schedule');
    $manage('install','bambustudio',1);
    $newRows=decode_schedule(file_get_contents($schedule));
    $newPath=array_values(array_diff(array_keys($newRows),[$other]))[0];
    check(is_file($newPath) && identify_wrapper(file_get_contents($newPath),$root)==='bambustudio' && !file_exists($marker),'fresh install creates one owned wrapper');
    $manage('install','bambustudio');
    check(count(decode_schedule(file_get_contents($schedule)))===2,'repeated installation remains idempotent');
    check(file_get_contents($schedule)===file_get_contents($runtime),'runtime schedule synchronized');
    echo "All follower manager tests passed.\n";
} finally { remove_tree($dir); }
