"""
水族館・動物園 訪問記録 JSON エディター
---------------------------------------
aquarium_zoo_log_v2.html に埋め込まれた site-data JSON を編集する Flet アプリ。

使い方:
  1. pip install flet
  2. この .py と aquarium_zoo_log_v2.html を同じフォルダに置く
  3. python aquarium_log_editor.py
     または
     python aquarium_log_editor.py "HTMLファイルのパス"

施設の追加・編集:
  id / name / type / location / summary / description

訪問記録の追加・編集:
  facilityId / date / title / content(JSON) / highlights

content は [{"type":"text","text":"..."}, {"type":"image","src":"...","caption":"...","thumbnail":true}]
のような配列で、文章と画像の順番を自由に指定できます。
"""

from __future__ import annotations

import json
import re
import sys
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import flet as ft


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_HTML = SCRIPT_DIR / "index.html"
SCRIPT_TAG_ID = "site-data"


def load_embedded_json(html_path: Path) -> tuple[str, dict[str, Any]]:
    """HTMLを読み込み、site-data のJSONを抽出する。"""
    if not html_path.exists():
        raise FileNotFoundError(f"HTMLファイルが見つかりません:\n{html_path}")

    html = html_path.read_text(encoding="utf-8")
    pattern = (
        rf'(<script\b[^>]*\bid=["\']{re.escape(SCRIPT_TAG_ID)}["\'][^>]*>)'
        rf'(.*?)'
        rf'(</script\s*>)'
    )
    match = re.search(pattern, html, flags=re.IGNORECASE | re.DOTALL)
    if not match:
        raise ValueError(
            f'HTML内に id="{SCRIPT_TAG_ID}" のscriptタグが見つかりません。'
        )

    try:
        data = json.loads(match.group(2).strip())
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"HTML内のJSONを解析できません。\n"
            f"{exc.msg}（{exc.lineno}行目・{exc.colno}列目）"
        ) from exc

    if not isinstance(data, dict):
        raise ValueError("site-data のJSONはオブジェクトである必要があります。")
    data.setdefault("facilities", [])
    data.setdefault("visits", [])
    if not isinstance(data["facilities"], list) or not isinstance(data["visits"], list):
        raise ValueError("facilities と visits は配列である必要があります。")
    return html, data


def save_embedded_json(html_path: Path, html: str, data: dict[str, Any]) -> None:
    """JSON部分だけを置換して保存する。初回保存前に .bak を作成する。"""
    pattern = (
        rf'(<script\b[^>]*\bid=["\']{re.escape(SCRIPT_TAG_ID)}["\'][^>]*>)'
        rf'(.*?)'
        rf'(</script\s*>)'
    )
    pretty_json = "\n" + json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    updated_html, count = re.subn(
        pattern,
        lambda m: m.group(1) + pretty_json + m.group(3),
        html,
        count=1,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if count != 1:
        raise ValueError("JSON部分をHTML内で特定できなかったため、保存を中止しました。")

    backup = html_path.with_suffix(html_path.suffix + ".bak")
    if not backup.exists():
        shutil.copy2(html_path, backup)

    html_path.write_text(updated_html, encoding="utf-8")


def option(key: str, text: str):
    """Fletのバージョン差を吸収してDropdownOptionを作成する。"""
    if hasattr(ft, "DropdownOption"):
        return ft.DropdownOption(key=key, text=text)
    return ft.dropdown.Option(key=key, text=text)


def main(page: ft.Page):
    page.title = "訪問記録 JSON エディター"
    page.window_width = 940
    page.window_height = 860
    page.padding = 18
    page.theme_mode = ft.ThemeMode.LIGHT
    page.scroll = ft.ScrollMode.AUTO

    initial_path = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else DEFAULT_HTML
    path_field = ft.TextField(
        label="編集するHTMLファイル",
        value=str(initial_path),
        expand=True,
        dense=True,
    )

    action_dropdown = ft.Dropdown(
        label="操作",
        width=130,
        value="add",
        options=[option("add", "追加"), option("edit", "編集")],
        dense=True,
    )
    collection_dropdown = ft.Dropdown(
        label="編集対象",
        width=180,
        value="facilities",
        options=[
            option("facilities", "facilities（施設）"),
            option("visits", "visits（訪問記録）"),
        ],
        dense=True,
    )
    record_dropdown = ft.Dropdown(
        label="編集する項目",
        expand=True,
        visible=False,
        dense=True,
    )

    form_area = ft.Column(spacing=10,horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    message = ft.Text("", selectable=True)
    state: dict[str, Any] = {
        "html": "",
        "data": None,
        "controls": {},
        "selected_index": None,
        "loaded_path": None,
    }

    def show_message(text: str, error: bool = False):
        message.value = text
        message.color = "#b3261e" if error else "#276749"
        page.update()

    def get_path() -> Path:
        raw = (path_field.value or "").strip()
        if not raw:
            raise ValueError("HTMLファイルのパスを入力してください。")
        return Path(raw).expanduser().resolve()

    def load_file(show_success: bool = True):
        path = get_path()
        html, data = load_embedded_json(path)
        state["html"] = html
        state["data"] = data
        state["loaded_path"] = path
        if show_success:
            show_message(
                f"読み込みました：施設 {len(data['facilities'])} 件 / "
                f"訪問記録 {len(data['visits'])} 件"
            )
        return data

    def facility_label(facility: dict[str, Any]) -> str:
        return f"{facility.get('name', '(名称未設定)')}  [{facility.get('id', '')}]"

    def visit_label(visit: dict[str, Any], index: int) -> str:
        facilities = state["data"]["facilities"]
        facility = next(
            (f for f in facilities if f.get("id") == visit.get("facilityId")),
            None,
        )
        facility_name = facility.get("name", "施設不明") if facility else "施設不明"
        date = visit.get("date", "日付未設定")
        title = visit.get("title", "タイトルなし")
        return f"{date}｜{facility_name}｜{title}（#{index + 1}）"

    def refresh_record_options():
        data = state["data"]
        if data is None:
            record_dropdown.options = []
            record_dropdown.value = None
            record_dropdown.visible = False
            return

        collection = collection_dropdown.value
        if collection == "facilities":
            records = data["facilities"]
            record_dropdown.options = [
                option(str(i), facility_label(item))
                for i, item in enumerate(records)
            ]
        else:
            records = data["visits"]
            record_dropdown.options = [
                option(str(i), visit_label(item, i))
                for i, item in enumerate(records)
            ]

        record_dropdown.value = None
        record_dropdown.visible = action_dropdown.value == "edit"
        state["selected_index"] = None

    def text_field(label: str, value: str = "", **kwargs):
        control = ft.TextField(
            label=label,
            value=value,
            multiline=kwargs.pop("multiline", False),
            min_lines=kwargs.pop("min_lines", None),
            max_lines=kwargs.pop("max_lines", None),
            dense=True,
            **kwargs,
        )
        return control

    def section_title(text: str):
        return ft.Text(text, size=16, weight=ft.FontWeight.BOLD)

    def render_form():
        form_area.controls.clear()
        state["controls"] = {}
        data = state["data"]
        if data is None:
            form_area.controls.append(ft.Text("先にHTMLファイルを読み込んでください。"))
            page.update()
            return

        collection = collection_dropdown.value
        is_edit = action_dropdown.value == "edit"
        idx = state["selected_index"]
        record = None
        if is_edit:
            if idx is None:
                form_area.controls.append(
                    ft.Text("上の「編集する項目」から編集対象を選択してください。")
                )
                page.update()
                return
            records = data[collection]
            if idx < 0 or idx >= len(records):
                form_area.controls.append(ft.Text("選択した項目が見つかりません。"))
                page.update()
                return
            record = records[idx]

        controls = state["controls"]

        if collection == "facilities":
            form_area.controls.append(section_title("施設情報"))
            controls["id"] = text_field(
                "id（半角英数字・ハイフン推奨）",
                str(record.get("id", "") if record else ""),
                read_only=is_edit,
                helper_text="訪問記録との紐付けに使います。編集時は変更できません。",
            )
            controls["name"] = text_field("施設名", str(record.get("name", "") if record else ""))
            controls["type"] = text_field("種別（例：水族館、動物園）", str(record.get("type", "") if record else ""))
            controls["location"] = text_field("所在地", str(record.get("location", "") if record else ""))
            controls["mapUrl"] = text_field("GoogleマップURL", str(record.get("mapUrl", "") if record else ""))
            controls["summary"] = text_field(
                "summary（トップページに表示する短い紹介）",
                str(record.get("summary", "") if record else ""),
                multiline=True, min_lines=2, max_lines=3,
            )
            controls["description"] = text_field(
                "description（詳細ページの紹介文）",
                str(record.get("description", "") if record else ""),
                multiline=True, min_lines=3, max_lines=6,
            )
            form_area.controls.extend([
                controls["id"],
                controls["name"],
                controls["type"],
                controls["location"],
                controls["mapUrl"],
                controls["summary"],
                controls["description"],
            ])
        else:
            form_area.controls.append(section_title("訪問記録"))
            facilities = data["facilities"]
            facility_options = [
                option(str(f.get("id", "")), facility_label(f))
                for f in facilities
            ]
            current_facility_id = str(record.get("facilityId", "") if record else "")
            controls["facilityId"] = ft.Dropdown(
                label="施設",
                options=facility_options,
                value=current_facility_id if any(
                    str(f.get("id", "")) == current_facility_id for f in facilities
                ) else None,
                dense=True,
            )
            controls["date"] = text_field(
                "訪問日（YYYY-MM-DD）",
                str(record.get("date", datetime.now().strftime("%Y-%m-%d")) if record else datetime.now().strftime("%Y-%m-%d")),
                helper_text="例：2026-11-29",
            )
            controls["title"] = text_field("タイトル", str(record.get("title", "") if record else ""))
            default_content = [
                {"type": "text", "text": "ここに訪問時の文章を書きます。"},
            ]
            content_value = record.get("content", default_content) if record else default_content
            controls["content"] = text_field(
                "content（文章・画像を表示順に並べるJSON配列）",
                json.dumps(content_value, ensure_ascii=False, indent=2),
                multiline=True, min_lines=10, max_lines=24,
                helper_text=(
                    '文章: {"type":"text","text":"本文"}\n'
                    '画像: {"type":"image","src":"images/施設名/photo.jpg",'
                    '"caption":"写真の説明","thumbnail":true}'
                ),
            )
            controls["highlights"] = text_field(
                "highlights（カンマ区切り）",
                ", ".join(record.get("highlights", []) if record else []),
                helper_text="例：クラゲ, 大水槽, 照明",
            )
            form_area.controls.extend([
                controls["facilityId"], controls["date"], controls["title"],
                controls["content"], controls["highlights"],
            ])
            if not facilities:
                form_area.controls.append(
                    ft.Text(
                        "施設が登録されていません。先に facilities から施設を追加してください。",
                        color="#b3261e",
                    )
                )

        form_area.controls.append(
            ft.Text(
                "保存するとHTML内のJSONだけを更新します。初回保存時に .bak バックアップを作成します。",
                size=12, color="#68777a",
            )
        )
        page.update()

    def on_action_change(e):
        refresh_record_options()
        render_form()

    def on_collection_change(e):
        refresh_record_options()
        render_form()

    def on_record_change(e):
        try:
            state["selected_index"] = int(record_dropdown.value)
        except (TypeError, ValueError):
            state["selected_index"] = None
        render_form()

    def on_load_click(e):
        try:
            load_file()
            refresh_record_options()
            render_form()
        except Exception as exc:
            show_message(f"読み込みエラー：{exc}", error=True)

    def validate_and_build_record() -> dict[str, Any]:
        c = state["controls"]
        collection = collection_dropdown.value

        if collection == "facilities":
            item = {
                "id": (c["id"].value or "").strip(),
                "name": (c["name"].value or "").strip(),
                "type": (c["type"].value or "").strip(),
                "location": (c["location"].value or "").strip(),
                "mapUrl": (c["mapUrl"].value or "").strip(),
                "summary": (c["summary"].value or "").strip(),
                "description": (c["description"].value or "").strip(),
            }
            if not item["id"]:
                raise ValueError("施設IDを入力してください。")
            if not item["name"]:
                raise ValueError("施設名を入力してください。")
            if not re.fullmatch(r"[A-Za-z0-9_-]+", item["id"]):
                raise ValueError("施設IDは半角英数字・ハイフン・アンダースコアで入力してください。")
            return item

        facility_id = c["facilityId"].value
        if not facility_id:
            raise ValueError("訪問先の施設を選択してください。")
        if not any(f.get("id") == facility_id for f in state["data"]["facilities"]):
            raise ValueError("選択した施設IDが facilities に存在しません。")

        date = (c["date"].value or "").strip()
        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("訪問日は YYYY-MM-DD 形式で入力してください。") from exc

        try:
            content = json.loads(c["content"].value or "[]")
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"content のJSONに誤りがあります：{exc.msg} "
                f"（{exc.lineno}行目・{exc.colno}列目）"
            ) from exc
        if not isinstance(content, list):
            raise ValueError("content は配列 [] で入力してください。")
        for i, block in enumerate(content):
            if not isinstance(block, dict):
                raise ValueError(f"content の {i + 1} 番目はJSONオブジェクトにしてください。")
            if block.get("type") not in ("text", "image"):
                raise ValueError(f"content の {i + 1} 番目の type は text または image にしてください。")

        highlights_text = (c["highlights"].value or "").strip()
        highlights = [x.strip() for x in re.split(r"[,、]", highlights_text) if x.strip()]
        return {
            "facilityId": facility_id,
            "date": date,
            "title": (c["title"].value or "").strip(),
            "content": content,
            "highlights": highlights,
        }

    def on_save_click(e):
        try:
            # 最新のHTMLを読み直してから変更することで、外部編集の上書きを減らす
            path = get_path()
            html, data = load_embedded_json(path)
            collection = collection_dropdown.value
            is_edit = action_dropdown.value == "edit"
            idx = state["selected_index"]

            if is_edit and idx is None:
                raise ValueError("編集する項目を選択してください。")

            new_record = validate_and_build_record()

            if collection == "facilities":
                if not is_edit:
                    if any(f.get("id") == new_record["id"] for f in data["facilities"]):
                        raise ValueError("同じ施設IDがすでに存在します。")
                    data["facilities"].append(new_record)
                else:
                    old_id = data["facilities"][idx].get("id")
                    new_record["id"] = old_id  # 編集時はIDを固定
                    data["facilities"][idx] = new_record
            else:
                if is_edit:
                    data["visits"][idx] = new_record
                else:
                    data["visits"].append(new_record)

            save_embedded_json(path, html, data)
            state["html"] = path.read_text(encoding="utf-8")
            state["data"] = data
            state["loaded_path"] = path
            refresh_record_options()
            render_form()
            verb = "更新" if is_edit else "追加"
            show_message(
                f"{verb}しました。HTMLを保存しました。\n"
                f"保存先：{path}\n"
                f"バックアップ：{path.with_suffix(path.suffix + '.bak')}"
            )
        except Exception as exc:
            show_message(f"保存エラー：{exc}", error=True)

    action_dropdown.on_change = on_action_change
    collection_dropdown.on_change = on_collection_change
    record_dropdown.on_change = on_record_change

    load_button = ft.ElevatedButton("HTMLを読み込む", on_click=on_load_click)
    save_button = ft.ElevatedButton("保存する", on_click=on_save_click)

    page.add(
        ft.Text("水族館・動物園 訪問記録 JSON エディター", size=22, weight=ft.FontWeight.BOLD),
        ft.Text(
            "HTMLファイルに埋め込まれた facilities / visits を追加・編集します。",
            color="#68777a",
        ),
        ft.Row([path_field, load_button], vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ft.Divider(),
        ft.Row(
            [action_dropdown, collection_dropdown, record_dropdown],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        ft.Divider(),
        form_area,
        ft.Row([save_button]),
        message,
    )

    # 起動時に既定のHTMLを読み込む
    try:
        load_file(show_success=False)
        refresh_record_options()
        render_form()
        show_message(
            f"準備完了：施設 {len(state['data']['facilities'])} 件 / "
            f"訪問記録 {len(state['data']['visits'])} 件"
        )
    except Exception as exc:
        render_form()
        show_message(
            f"HTMLを自動で読み込めませんでした。\n{exc}\n"
            "上のパスを確認して「HTMLを読み込む」を押してください。",
            error=True,
        )


if __name__ == "__main__":
    if hasattr(ft, "run"):
        ft.run(main)
    else:
        ft.app(target=main)
