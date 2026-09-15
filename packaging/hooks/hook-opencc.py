"""The pure Python OpenCC implementation loads its JSON and text dictionaries."""

from PyInstaller.utils.hooks import collect_data_files

datas = collect_data_files("opencc")
