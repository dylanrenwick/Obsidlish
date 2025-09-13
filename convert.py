import re
import os
from logging import Logger
from pathlib import Path
from slugify import slugify
from typing import Union
from urllib.parse import quote, unquote

def slugify_path(path: Union[str, Path], no_suffix: bool) -> Path:
    """
    Slugifies every component of a path. Note that '../xxx' will get slugified to '/xxx'.
    Always use absolute paths.
    `no_suffix=True` when path is URL or directory (slugify everything including extension).
    """

    path = Path(str(path).lower())
    if no_suffix:
        os_path = "/".join(slugify(item) for item in path.parts)
        name = ""
        suffix = ""
    else:
        os_path = "/".join(slugify(item) for item in str(path.parent).split("/"))
        name = ".".join(slugify(item) for item in path.stem.split("."))
        suffix = path.suffix

    if name != "" and suffix != "":
        return Path(os_path) / f"{name}{suffix}"
    elif suffix == "":
        return Path(os_path) / name
    else:
        return Path(os_path)

class ConverterInfo:
    def __init__(self, sections: list[str], links: list[(str, str)]):
        self.sections = sections
        self.links = links

    def add(self, other: "ConverterInfo"):
        self.sections.extend(other.sections)
        self.links.extend(other.links)

class LinkConverter:
    def __init__(self, log: Logger, root: Path, src: Path, out: Path):
        log.debug(f'Creating converter in {root} from {src} to {out}')
        self.log = log
        # ../Obsidlish_out
        self.root = root.resolve()
        # /docs/
        self.src = src
        # /content/
        self.out = out

    def convert(self) -> ConverterInfo:
        self.log.debug(f'Scanning {self.src} for files to convert')
        slug_root = slugify(self.src.name)
        dir_path = self.out / self.src.parent / slug_root
        if not (self.root / dir_path).is_dir():
            self.log.debug(f'Creating section directory {dir_path}')
            os.makedirs(self.root / dir_path)
        self.make_section(dir_path, self.src.name)

        info = ConverterInfo([], [])
        for path in (self.root / self.src).iterdir():
            rel_path = path.relative_to(self.root)
            if path.is_dir():
                info.add(LinkConverter(self.log, self.root, rel_path, self.out).convert())
            elif path.is_file():
                info.links.extend(self.convert_file(rel_path))
        return info

    def convert_file(self, path: Path) -> list[(str, str)]:
        self.log.debug(f'Found file {path}')
        slug_name = slugify(path.stem) + ''.join(path.suffixes)
        self.log.debug(f'Converting to {self.src / slug_name}')

        old_path = self.root / path
        self.log.debug(f'{self.out} / {self.src} / {slug_name}')
        new_path = self.root / self.out / self.src / slug_name

        links = []
        new_lines = []
        with open(old_path, 'r') as f:
            lines = f.readlines()
            for line, new_links in [self.convert_links(line) for line in lines]:
                new_lines.append(line)
                links.extend([(new_path, link) for link in new_links])
        with open(new_path, 'w') as f:
            self.log.debug(f'Writing {len(new_lines)} lines to {new_path}')
            f.writelines(new_lines)
        return links

    def convert_links(self, line: str) -> (str, list[str]):
        links = []
        for combined, title, url, md, header in re.findall(r"\[((.*?)\]\((?!http)(\S*?)(/.md)?(#\S+)?)\)", line):
            if md is None or re.match(r"\[.*?\]\(\S*?\)", combined) is not None:
                continue
            self.log.debug(f'Found link {combined}')
            abs_url = (self.root / self.src / unquote(url)).resolve().relative_to(self.root)
            abs_url = '/' + str(abs_url.parent / slugify(abs_url.stem)).replace('\\', '/')
            links.append(abs_url)
            new_link = f"[{title}]({abs_url}{header})"
            self.log.debug(f'Replacing with {new_link}')
            line = line.replace(f'[{combined})', new_link)
        return (line, links)

    def make_section(self, path: Path, section_name: str):
        index_path = self.root / path / '_index.md'
        if not index_path.is_file():
            self.log.info(f'Creating section page for {section_name} at {index_path}')
            with open(index_path, 'w') as f:
                f.write('---\n')
                f.write(f'title: "{section_name}"\n')
                f.write('template: docs/section.html')
                f.write('---\n')
"""
    @classmethod
    def convert(cls, log: Logger, src: Path, out: Path):
        cls(log, src, out).convert()
        # iterate over all paths in src
        # for each path:
        #   if it's a directory, recurse
        #   if it's a file, iterate over all lines, for each line:
        #       find any markdown links that link to local pages
        #       replace the destination url with the new slugified url
        #       write the new line to the new file, in a slugified directory, with a slugified filename

        for path in src.iterdir():
            log.debug(f'Found path {path}')
            if path.is_dir():
                convert(path, out / slug_root)
            elif path.is_file():
                log.debug(f'Converting file {path}')
                new_lines = []
                with open(path, 'r') as f:
                    lines = f.readlines()
                    links = 0
                    for line in lines:
                        new_line = line
                        for combined, title, url, md, header in re.findall(r"\[((.*?)\]\((?!http)(\S*?)(/.md)?(#\S+)?)\)", line):
                            if re.match(r"\[.*?\]\(\S*?\)", combined) is not None:
                                continue
                            abs_url = (Path("/docs/") / slug_root / unquote(url)).resolve().relative_to("/docs/")
                            log.debug(str(abs_url))
                            new_line = new_line.replace(combined, f"[{title}]({abs_url}{header})")
                        start = 0
                        while (next_find := new_line.find('](', start)) != -1:
                            next_find += 2
                            end = new_line.find(')', next_find)
                            if end == -1:
                                break
                            link = new_line[next_find:end]
                            if link.startswith('/') or link.startswith('\\') or link.startswith('..'):
                                link = re.sub(r"%20", r" ", link)
                                log.debug(f'Found link {link}')
                                link_path = Path(link)
                                if link_path.is_file():
                                    new_link = slugify(str(link_path))
                                    log.debug(f'Updating link to {new_link}')
                                    new_line = new_line[:next_find] + new_link + new_line[end:]
                            start = end
                        new_lines.append(new_line)
                new_name = slugify(path.stem) + '.'.join(path.suffixes)
                new_path = out / slug_root / new_name
                log.debug(f'Writing new file to {new_path}')
                with open(new_path, 'w') as f:
                    f.writelines(new_lines)
        return True
"""
