"""Server-only backup retention and SMTP alerts. No Docker dependency."""
import calendar
import hashlib
import os
import re
import smtplib
import ssl
import sys
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

BASE = Path('/var/backups/bc-ta-2026-live-backup')
PROJECT = 'bc-tasystem-2026-live'
FILES = {'database.dump', 'media.tar.gz', 'archive.list', 'manifest.txt'}
FORMAT = '%Y%m%dT%H%M%SZ'


def expires(start):
    year, month = start.year + (start.month + 5) // 12, (start.month + 5) % 12 + 1
    return start.replace(year=year, month=month,
                         day=min(start.day, calendar.monthrange(year, month)[1]))


def verified(folder, stamp):
    items = list(folder.iterdir())
    if {p.name for p in items} != FILES | {'SHA256SUMS'}:
        return False
    if any(p.is_symlink() or not p.is_file() for p in items):
        return False
    manifest = (folder / 'manifest.txt').read_text().splitlines()
    if manifest[:2] != ['Backup started UTC ' + stamp, 'Project ' + PROJECT]:
        return False
    sums = (folder / 'SHA256SUMS').read_text().splitlines()
    if len(sums) != len(FILES):
        return False
    for name in FILES:
        digest = hashlib.sha256()
        with (folder / name).open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        if digest.hexdigest() + '  ' + name not in sums:
            return False
    return True


def retain(base, now, apply=False):
    if base.is_symlink() or not base.is_dir():
        raise RuntimeError('Invalid backup directory')
    backups = []
    for folder in base.iterdir():
        match = re.fullmatch(PROJECT + r'-(\d{8}T\d{6}Z)-[A-Za-z0-9]{8}', folder.name)
        if not match or folder.is_symlink() or not folder.is_dir():
            continue
        backups.append((datetime.strptime(match[1], FORMAT), folder))
    backups.sort()
    if not backups:
        raise RuntimeError('No completed live backup')
    newest, latest = backups[-1]
    if newest > now or expires(newest) <= now or not verified(latest, newest.strftime(FORMAT)):
        raise RuntimeError('No verified recent backup. Cleanup blocked.')
    expired = [(t, p) for t, p in backups[:-1] if expires(t) <= now]
    if not all(verified(p, t.strftime(FORMAT)) for t, p in expired):
        raise RuntimeError('Unexpected archive contents. Cleanup blocked.')
    print('Verified newest backup. Expired archives:', len(expired), 'apply:', apply)
    if apply:
        for _, folder in expired:
            for name in sorted(FILES | {'SHA256SUMS'}):
                (folder / name).unlink()
            folder.rmdir()


def notify(mode):
    env = {}
    for line in (Path.home() / 'bc-tasystem-2026/.env').read_text().splitlines():
        key, _, value = line.partition('=')
        if key.startswith('EMAIL_') or key == 'DEFAULT_FROM_EMAIL':
            env[key] = value.strip().strip("'")
    recipient = Path('/etc/bc-ta-backup-recipient').read_text().strip()
    if not re.fullmatch(r'[^\s,;<>@]+@[^\s,;<>@]+', recipient):
        raise ValueError('Invalid recipient')
    msg = EmailMessage()
    msg['From'] = env.get('DEFAULT_FROM_EMAIL') or env['EMAIL_HOST_USER']
    msg['To'] = recipient
    test = mode == 'test'
    msg['Subject'] = 'TA Connect backup alert test' if test else 'TA Connect backup or retention failed'
    msg.set_content(('This is the requested setup test. No failure triggered this message.'
                     if test else 'The production backup or six-month cleanup failed. Check the latest verified backup, available disk space and the service journal before relying on this run.')
                    + '\nUTC time: ' + datetime.utcnow().isoformat(timespec='seconds')
                    + '\nService: bc-ta-2026-live-backup.service')
    context = ssl.create_default_context()
    args = (env.get('EMAIL_HOST', 'smtp.gmail.com'), int(env.get('EMAIL_PORT', '587')))
    secure = env.get('EMAIL_USE_SSL', 'false').lower() in ('true','1','yes','on','y','t')
    with (smtplib.SMTP_SSL(*args, timeout=25, context=context) if secure else
          smtplib.SMTP(*args, timeout=25)) as smtp:
        if not secure:
            smtp.starttls(context=context)
        smtp.login(env['EMAIL_HOST_USER'], env['EMAIL_HOST_PASSWORD'])
        smtp.send_message(msg)
    print('SMTP accepted the notification')


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode in ('preview', 'cleanup'):
        retain(BASE, datetime.utcnow(), mode == 'cleanup')
    elif mode in ('test', 'failure'):
        try:
            notify(mode)
        except Exception as exc:
            sys.exit('Notification failed: ' + type(exc).__name__)
    else:
        sys.exit('Unknown mode')
