import shutil
from collections import defaultdict
from datetime import datetime

import jellyfish
import numpy as np
import pandas as pd
from pathlib import Path
import re
import streamlit as st
import unicodedata

end_path = "dokuwiki/data/pages"
ROOT = Path(__file__).absolute().parent.parent.parent.parent / end_path
#ROOT = Path("D://Users//mimmo//Downloads//JD//DokuWiki//DokuWiki") / end_path
BACKUP_ROOT = Path(__file__).parent.parent.parent / "backup"


def remove_from_session(*keys_to_remove):
    for key in keys_to_remove:
        if key in st.session_state:
            st.session_state.pop(key)


# https://stackoverflow.com/a/518232
def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s)
                   if unicodedata.category(c) != 'Mn')


def fetch_file_list():
    files = []
    for folder, _, file_list in ROOT.walk():
        for file in file_list:
            file_path = Path(folder) / file
            if file_path.is_file() and file_path.suffix == ".txt":
                files.append(str(file_path.relative_to(ROOT)))
    return np.array(files)


def find_nearest_matches(kw, files):
    distances = np.empty_like(files, dtype=float)
    for idx, file_path in enumerate(files):
        distances[idx] = jellyfish.damerau_levenshtein_distance(Path(file_path).stem, kw)
    to_keep = np.argsort(distances)[:10]
    return pd.DataFrame({"Page": files[to_keep], "Distance": distances[to_keep]})


def choose_exp_to_replace():
    st.session_state.file_selected = None
    if "df_selection" in st.session_state:
        selection = st.dataframe(st.session_state.df_selection,
                                 on_select=lambda:
                                 remove_from_session("possible_backlink",
                                                     "possible_backlink", "backlink_to_do"),
                                 selection_mode="single-row", hide_index=True)
        if selection.selection.rows:
            st.session_state.file_selected = Path(st.session_state.df_selection.Page[selection.selection.rows[0]])
            st.header("Enter in the table the list of expression to replace")
            st.session_state.df_to_replace = pd.DataFrame(
                {"Expressions to replace": [st.session_state.file_selected.stem]})
            wd_to_replace = st.data_editor(st.session_state.df_to_replace, num_rows="dynamic")
            search_for_replace = st.button("Search for backlink", type="primary")
        else:
            wd_to_replace = None
            search_for_replace = False
    else:
        wd_to_replace = None
        search_for_replace = False
    return wd_to_replace, search_for_replace


def get_existing_backlinks(txt):
    starts = []
    ends = []
    pos = 0
    pattern = r"\[\[.*]]|\{\{.*}}"
    search = re.search(pattern, txt)
    while search:
        starts.append(search.start() + pos)
        ends.append(search.end() + pos)
        pos += search.end()
        search = re.search(pattern, txt[pos:])
    return np.array(starts), np.array(ends)


def get_possible_backlink(words_to_replace):
    file_list = fetch_file_list()
    n_files = len(file_list)
    possibilities = defaultdict(lambda: [])
    area_padding = 50
    bar = st.progress(0, text="Searching for backlinks: ")
    for idx_file, file in enumerate(file_list):
        with open(ROOT / file, "r", encoding='utf-8') as f:
            txt_original = f.read()
            txt = strip_accents(txt_original).lower()
            starts, ends = get_existing_backlinks(txt)
            for word in words_to_replace["Expressions to replace"]:
                if word is not None:
                    word = strip_accents(word).lower()
                    pos = 0
                    regex = rf"([^a-zA-Z]|^)({word})([^a-zA-Z]|$)"
                    search = re.search(regex, txt)
                    while search:
                        start = pos + search.start(2)
                        end = pos + search.end(2)
                        in_backlink = (starts < start) * (ends > end)
                        if not in_backlink.any():
                            possibilities["Page"].append(str(file))
                            possibilities["Expression"].append(word)
                            possibilities["Area"].append(
                                txt_original[max(0, start - area_padding):min(end + area_padding, len(txt_original))])
                            possibilities["Span"].append((start, end))
                        pos = end
                        search = re.search(regex, txt[pos:])
        bar.progress((idx_file + 1) / n_files,
                     text=f"Searching for backlinks: {idx_file + 1}/{n_files} files scanned")
    return pd.DataFrame(possibilities)


def integrate_backlinks(ids_to_replace, replacement):
    selected_possibilities = st.session_state.possible_backlink.iloc[ids_to_replace]
    pages = selected_possibilities["Page"].unique()
    date = datetime.now().isoformat(sep="_", timespec="seconds"
                                    ).replace(":", "h", 1
                                              ).replace(":", "m", 1) + "s"
    for page in pages:
        backup_folder = BACKUP_ROOT / Path(page).stem
        backup_folder.mkdir(exist_ok=True, parents=True)
        file = ROOT / page

        shutil.copy(file, backup_folder)
        (backup_folder / file.name).rename(backup_folder / file.with_stem(f"{file.stem}_{date}").name)

        with open(file, "r", encoding='utf-8') as f:
            txt = f.read()

        sub_df = selected_possibilities[selected_possibilities["Page"] == page]
        spans = sub_df["Span"]
        spans = spans.sort_values(ascending=False)
        for span in spans:
            txt = txt[:span[0]] + replacement + txt[span[1]:]

        with open(file, "w", encoding="utf-8") as f:
            f.write(txt)


st.title('SADBS')
st.header("Expression to search for")
keyword = st.text_input("Enter a page name")
send_bt = st.button("Search", type="primary")

if send_bt or "df_selection" in st.session_state:
    st.header("Closest matches")

if send_bt:
    remove_from_session('df_selection', "possible_backlink")
    keyword_for_search = strip_accents(keyword.replace(" ", "_").replace("'", "_").lower())

    file_lst = fetch_file_list()
    st.session_state.df_selection = find_nearest_matches(keyword_for_search, file_lst)

words, search_for_backlink = choose_exp_to_replace()

if search_for_backlink or "possible_backlink" in st.session_state:
    st.header("Backlink proposition")

if search_for_backlink:
    remove_from_session("possible_backlink", "backlink_to_do")
    st.session_state.possible_backlink = get_possible_backlink(words)

if "possible_backlink" in st.session_state:
    backlink_to_do = st.dataframe(st.session_state.possible_backlink, column_config={"Span": None},
                                  on_select="rerun", selection_mode="multi-row", hide_index=True)
    stem = st.session_state.file_selected.stem
    replace_by = st.text_input("Replace expression by",
                               value="[[" +
                                     ":".join(
                                         map(
                                             lambda parent: parent.name,
                                             st.session_state.file_selected.parents)) +
                                     f"{stem[0].upper()}{stem[1:]}|{stem}]]")
    change_backlink = st.button("Change selected", type="primary")
    if change_backlink:
        to_do_selected = backlink_to_do.selection.rows
        if to_do_selected:
            integrate_backlinks(to_do_selected, replace_by)
            st.success("Backlinks integrated")
        else:
            st.warning("Please select at least a backlink")


# TODO: Récupérer l'arborescence des fichiers
# TODO: Backup history
