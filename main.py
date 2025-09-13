import logging
import os
import rtoml
import shutil
import subprocess
import sys
from distutils.dir_util import copy_tree
from pathlib import Path

from convert import LinkConverter

log = logging.getLogger(__name__)
log.setLevel(logging.DEBUG)

def run_sub(result: subprocess.CompletedProcess, name: str = 'Subprocess') -> bool:
    if result.returncode != 0:
        log.error(f'{name} failed with code {result.returncode}')
        log.error('Error output:')
        log.error(result.stderr)
        return False
    log.debug(f'{name} completed with code {result.returncode}')
    if len(result.stdout) > 0:
        log.debug('Output:\n' + result.stdout.decode('utf-8').strip())
    else:
        log.debug('No output given.')
    if len(result.stderr) > 0:
        log.debug('Error output:\n' + result.stderr.decode('utf-8').strip())
    return True

def export(src: Path, out: Path):
    result = subprocess.run(['obsidian-export', src, out], capture_output = True)
    return run_sub(result, 'Obsidian Export')

def zola_build(project: Path):
    result = subprocess.run(['zola', 'build'], cwd = project, capture_output = True)
    return run_sub(result, 'Zola Build')

def zola_init(project: Path):
    log.debug(f'Copying zola_template to {project}')
    copy_tree('./zola_template/', str(project))

def clean(project: Path):
    if project.is_dir():
        shutil.rmtree(project)

def zola_config(cfg: dict, project: Path):
    config_path = project / 'config.toml'
    if not config_path.is_file():
        log.critical(f'Zola config file {config_path} not found.')
        return False
    with open(config_path, 'r') as f:
        lines = f.readlines()
        new_lines = []
        for line in lines:
            if line.startswith('base_url'):
                new_lines.append(f'base_url = "{cfg["base_url"]}"\n')
            elif line.startswith('title'):
                new_lines.append(f'title = "{cfg["title"]}"\n')
            else:
                new_lines.append(line)
    with open(config_path, 'w') as f:
        f.writelines(new_lines)
    return True

def load_config(config: Path) -> dict or False:
    stdout_hndlr = logging.StreamHandler(sys.stdout)
    stdout_hndlr.setLevel(logging.DEBUG)

    formatter = logging.Formatter('[%(asctime)s | %(levelname)s]> %(message)s')
    stdout_hndlr.setFormatter(formatter)

    logging.basicConfig(handlers=[stdout_hndlr], force=True)

    if not config.is_file():
        log.critical(f'Config file {config} not found.')
        return False

    cfg = rtoml.load(config)

    if 'log' in cfg:
        log_cfg = cfg['log']
        if 'file' in log_cfg:
            log_file = Path(log_cfg['file'])
            if not log_file.is_file():
                log_file.touch()
            file_hndlr = logging.FileHandler(log_file)
            file_hndlr.setLevel(logging.DEBUG)
            file_hndlr.setFormatter(formatter)
            stdout_hndlr.setLevel(logging.INFO)
            log.addHandler(file_hndlr)
        if 'level' in log_cfg:
            lvl = log_cfg['level'].upper()
            if lvl == 'DEBUG':
                stdout_hndlr.setLevel(logging.DEBUG)
            elif lvl == 'INFO':
                stdout_hndlr.setLevel(logging.INFO)
            elif lvl == 'WARNING':
                stdout_hndlr.setLevel(logging.WARNING)
            elif lvl == 'ERROR':
                stdout_hndlr.setLevel(logging.ERROR)
            elif lvl == 'CRITICAL':
                stdout_hndlr.setLevel(logging.CRITICAL)
            else:
                log.warning(f'Invalid log level {lvl}, defaulting to DEBUG')
                stdout_hndlr.setLevel(logging.DEBUG)

    if not 'vault' in cfg:
        log.critical('Vault path not found in config file.')
        return False
    if not 'output' in cfg:
        log.critical('Output path not found in config file.')
        return False

    if not 'zola' in cfg:
        log.critical('Zola section not found in config file.')
        return False
    zola_cfg = cfg['zola']
    if not 'base_url' in zola_cfg:
        log.critical('Base URL not found in Zola section of config file.')
        return False
    if not 'title' in zola_cfg:
        log.critical('Title not found in Zola section of config file.')
        return False

    return cfg

def main(config: Path):
    cfg = load_config(config)
    if not cfg:
        return

    vault_path = Path(cfg['vault'])
    project_path = Path(cfg['output'])
    export_path = project_path / 'docs'
    final_path = project_path / 'content'

    log.debug(f'Loaded config file from {config}')
    log.debug(f'\tVault: {vault_path}')
    log.debug(f'\tProject: {project_path}')

    if not vault_path.is_dir():
        log.critical(f'Vault path {vault_path} not found.')
        return

    log.info(f'Cleaning project directory {project_path}')
    clean(project_path)
    if project_path.is_dir():
        log.critical(f'Failed to clean project directory {project_path}.')
        log.critical('If project directory is not cleaned, zola init will fail, exiting.')
        return
    else:
        os.makedirs(project_path)

    log.info(f'Initializing Zola project at {project_path}')
    zola_init(project_path)

    if not export_path.is_dir():
        os.makedirs(export_path)
    if not final_path.is_dir():
        os.makedirs(final_path)

    log.info(f'Running export tool on {vault_path}, exporting to {export_path}')
    if not export(vault_path, export_path):
        log.critical('Export failed, exiting.')
        return
    log.info(f'Running conversion on {export_path}, converting to {final_path}')
    converter = LinkConverter(log, project_path, export_path.relative_to(project_path), final_path.relative_to(project_path))
    converter.convert()
    """
    if not convert(export_path, final_path):
        log.critical('Conversion failed, exiting.')
        return"""
    log.info(f'Updating Zola config based on Obsidlish config')
    if not zola_config(cfg['zola'], project_path):
        log.critical('Failed to update Zola config, exiting.')
        return
    log.info(f'Running Zola on {project_path}')
    if not zola_build(project_path):
        log.critical('Zola failed, exiting.')
        return
    public_path = project_path / 'public'
    log.info(f'Done! Final results found at {public_path}')

if __name__ == '__main__':
    config = Path.cwd() / Path('config.toml')
    if len(sys.argv) > 1:
        config = Path(sys.argv[1])
    main(config)
