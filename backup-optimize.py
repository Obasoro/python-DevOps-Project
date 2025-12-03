#!/usr/bin/env python3
"""
Optimized Backup Utility
Combines file and database backup with improved performance and features
"""

import os
import sys
import shutil
import zipfile
import argparse
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List, Dict, Any
import subprocess
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('backup.log')
    ]
)
logger = logging.getLogger(__name__)

class BackupManager:
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.backup_dir = self.config.get('backup_dir', str(Path.home() / 'backups'))
        self.retention_days = self.config.get('retention_days', 30)
        self.max_workers = self.config.get('max_workers', 4)
        self.db_config = self.config.get('database', {})
        
        # Ensure backup directory exists
        Path(self.backup_dir).mkdir(parents=True, exist_ok=True)

    @staticmethod
    def get_timestamp() -> str:
        """Generate standardized timestamp for backup naming"""
        return datetime.now().strftime('%Y%m%d_%H%M%S')

    def create_file_backup(self, source: str, dest: Optional[str] = None) -> str:
        """Create a compressed backup of a file or directory"""
        source_path = Path(source).expanduser().resolve()
        if not source_path.exists():
            raise FileNotFoundError(f"Source not found: {source}")
            
        timestamp = self.get_timestamp()
        dest_dir = Path(dest).expanduser() if dest else Path(self.backup_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        
        backup_name = f"{source_path.name}_backup_{timestamp}"
        backup_path = dest_dir / f"{backup_name}.zip"
        
        logger.info(f"Creating backup of {source_path}...")
        
        try:
            if source_path.is_file():
                with zipfile.ZipFile(backup_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                    zipf.write(source_path, arcname=source_path.name)
            else:
                shutil.make_archive(str(dest_dir / backup_name), 'zip', source_path)
            
            size_mb = backup_path.stat().st_size / (1024 * 1024)
            logger.info(f"Backup created: {backup_path} ({size_mb:.2f} MB)")
            return str(backup_path)
            
        except Exception as e:
            logger.error(f"Backup failed: {e}")
            if backup_path.exists():
                backup_path.unlink()
            raise

    def backup_database(self) -> Optional[str]:
        """Backup configured database"""
        db_type = self.db_config.get('type', '').lower()
        if not db_type:
            logger.warning("No database type configured")
            return None
            
        timestamp = self.get_timestamp()
        backup_dir = Path(self.backup_dir) / 'database'
        backup_dir.mkdir(exist_ok=True)
        
        try:
            if db_type == 'postgresql':
                return self._backup_postgres(backup_dir, timestamp)
            elif db_type == 'mysql':
                return self._backup_mysql(backup_dir, timestamp)
            elif db_type == 'mongodb':
                return self._backup_mongodb(backup_dir, timestamp)
            else:
                logger.error(f"Unsupported database type: {db_type}")
                return None
        except Exception as e:
            logger.error(f"Database backup failed: {e}")
            return None

    def _backup_postgres(self, backup_dir: Path, timestamp: str) -> str:
        """Backup PostgreSQL database"""
        dump_file = backup_dir / f"pg_dump_{timestamp}.sql"
        env = os.environ.copy()
        
        if password := self.db_config.get('password'):
            env['PGPASSWORD'] = password
            
        cmd = [
            'pg_dump',
            '-h', self.db_config.get('host', 'localhost'),
            '-p', str(self.db_config.get('port', 5432)),
            '-U', self.db_config.get('username', 'postgres'),
            '-d', self.db_config.get('name', 'postgres'),
            '-f', str(dump_file)
        ]
        
        subprocess.run(cmd, env=env, check=True, capture_output=True, text=True)
        return self._compress_backup(dump_file)

    def _backup_mysql(self, backup_dir: Path, timestamp: str) -> str:
        """Backup MySQL database"""
        dump_file = backup_dir / f"mysql_dump_{timestamp}.sql"
        cmd = [
            'mysqldump',
            '--single-transaction',
            '--routines',
            '--triggers',
            '--add-drop-database',
            f"--host={self.db_config.get('host', 'localhost')}",
            f"--port={self.db_config.get('port', 3306)}",
            f"--user={self.db_config.get('username', 'root')}",
            self.db_config.get('name', 'mysql')
        ]
        
        if password := self.db_config.get('password'):
            cmd.append(f"--password={password}")
            
        with open(dump_file, 'w') as f:
            subprocess.run(cmd, stdout=f, check=True, stderr=subprocess.PIPE, text=True)
            
        return self._compress_backup(dump_file)

    def _backup_mongodb(self, backup_dir: Path, timestamp: str) -> str:
        """Backup MongoDB database"""
        backup_path = backup_dir / f"mongodump_{timestamp}"
        cmd = [
            'mongodump',
            f"--host={self.db_config.get('host', 'localhost')}",
            f"--port={self.db_config.get('port', 27017)}",
            f"--db={self.db_config.get('name', 'admin')}",
            f"--out={backup_path}"
        ]
        
        if username := self.db_config.get('username'):
            cmd.append(f"--username={username}")
        if password := self.db_config.get('password'):
            cmd.append(f"--password={password}")
            
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        return self._compress_backup(backup_path)

    def _compress_backup(self, path: Path) -> str:
        """Compress backup file or directory"""
        if path.is_dir():
            archive_path = path.with_suffix('.zip')
            shutil.make_archive(str(archive_path.with_suffix('')), 'zip', path)
            shutil.rmtree(path)
        else:
            archive_path = path.with_suffix('.zip')
            with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                zipf.write(path, arcname=path.name)
            path.unlink()
            
        size_mb = archive_path.stat().st_size / (1024 * 1024)
        logger.info(f"Database backup created: {archive_path} ({size_mb:.2f} MB)")
        return str(archive_path)

    def cleanup_old_backups(self, pattern: str = '*_backup_*.zip') -> None:
        """Remove backups older than retention period"""
        backup_dir = Path(self.backup_dir)
        cutoff_date = datetime.now() - timedelta(days=self.retention_days)
        deleted = 0
        
        for backup_file in backup_dir.rglob(pattern):
            if backup_file.is_file():
                file_time = datetime.fromtimestamp(backup_file.stat().st_mtime)
                if file_time < cutoff_date:
                    try:
                        backup_file.unlink()
                        deleted += 1
                        logger.info(f"Deleted old backup: {backup_file}")
                    except Exception as e:
                        logger.error(f"Error deleting {backup_file}: {e}")
        
        if deleted > 0:
            logger.info(f"Cleaned up {deleted} old backup(s)")
        else:
            logger.info("No old backups to clean up")

    def list_backups(self, pattern: str = '*_backup_*.zip') -> None:
        """List available backups with details"""
        backup_dir = Path(self.backup_dir)
        backups = sorted(backup_dir.rglob(pattern), key=os.path.getmtime, reverse=True)
        
        if not backups:
            logger.info("No backups found")
            return
            
        logger.info("Available backups:")
        for backup in backups:
            size_mb = backup.stat().st_size / (1024 * 1024)
            mod_time = datetime.fromtimestamp(backup.stat().st_mtime)
            age = (datetime.now() - mod_time).days
            logger.info(
                f"- {backup.name}\n"
                f"  Size: {size_mb:.2f} MB | "
                f"Age: {age} days | "
                f"Modified: {mod_time.strftime('%Y-%m-%d %H:%M:%S')}"
            )

def parse_arguments():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(description='Optimized Backup Utility')
    subparsers = parser.add_subparsers(dest='command', required=True)
    
    # File backup command
    file_parser = subparsers.add_parser('file', help='Backup files or directories')
    file_parser.add_argument('source', help='Source file or directory to back up')
    file_parser.add_argument('--dest', help='Destination directory (default: ~/backups)')
    
    # Database backup command
    db_parser = subparsers.add_parser('db', help='Backup database')
    db_parser.add_argument('--type', choices=['postgresql', 'mysql', 'mongodb'], 
                         help='Database type')
    db_parser.add_argument('--host', help='Database host')
    db_parser.add_argument('--port', type=int, help='Database port')
    db_parser.add_argument('--name', help='Database name')
    db_parser.add_argument('--user', help='Database username')
    db_parser.add_argument('--password', help='Database password')
    
    # Common arguments
    for p in [file_parser, db_parser]:
        p.add_argument('--retention-days', type=int, default=30,
                      help='Number of days to keep backups (default: 30)')
        p.add_argument('--backup-dir', help='Backup directory (default: ~/backups)')
    
    # List command
    list_parser = subparsers.add_parser('list', help='List available backups')
    list_parser.add_argument('--pattern', default='*_backup_*.zip',
                           help='Pattern to match backup files')
    
    # Cleanup command
    cleanup_parser = subparsers.add_parser('cleanup', help='Clean up old backups')
    cleanup_parser.add_argument('--pattern', default='*_backup_*.zip',
                              help='Pattern to match backup files')
    
    return parser.parse_args()

def main():
    """Main entry point"""
    args = parse_args()
    
    # Initialize backup manager with config
    config = {
        'backup_dir': args.backup_dir,
        'retention_days': args.retention_days,
    }
    
    if hasattr(args, 'type') and args.type:
        config['database'] = {
            'type': args.type,
            'host': args.host,
            'port': args.port,
            'name': args.name,
            'username': args.user,
            'password': args.password
        }
    
    manager = BackupManager(config)
    
    try:
        if args.command == 'file':
            manager.create_file_backup(args.source, args.dest)
        elif args.command == 'db':
            manager.backup_database()
        elif args.command == 'list':
            manager.list_backups(args.pattern)
        elif args.command == 'cleanup':
            manager.cleanup_old_backups(args.pattern)
            
    except Exception as e:
        logger.error(f"Operation failed: {e}")
        sys.exit(1)

if __name__ == '__main__':
    main()





