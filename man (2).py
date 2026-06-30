# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Шмэлькa | @hairpin01
# Ported to Heroku userbot

from __future__ import annotations

import asyncio
from html import escape
from typing import Any

from herokutl.tl.types import (
    DocumentAttributeImageSize,
    InputWebDocument,
    Message,
)

from .. import loader, utils

CUSTOM_EMOJI = {
    "crystal": '<tg-emoji emoji-id="5332762073388578651">🎮</tg-emoji>',
    "dna": '<tg-emoji emoji-id="5332762073388578651">❔</tg-emoji>',
    "alembic": '<tg-emoji emoji-id="5411243692960810848">🤔</tg-emoji>',
    "snowflake": '<tg-emoji emoji-id="5431895003821513760">❄️</tg-emoji>',
    "blocked": '<tg-emoji emoji-id="5332439413970469607">🚫</tg-emoji>',
    "pancake": '<tg-emoji emoji-id="5303396278179210513">👾</tg-emoji>',
    "confused": '<tg-emoji emoji-id="5408830797513784663">❓</tg-emoji>',
    "map": '<tg-emoji emoji-id="5332373172689860602">🚫</tg-emoji>',
    "tot": '<tg-emoji emoji-id="5404696015318054899">▪️</tg-emoji>',
    "eye_off": '<tg-emoji emoji-id="5228686859663585439">👁</tg-emoji>',
    "bot": '<tg-emoji emoji-id="5372981976804366741">🤖</tg-emoji>',
}

ZERO_WIDTH_CHAR = "\u2060"

_METADATA_CACHE: dict[str, tuple[float, dict]] = {}
_METADATA_LOCKS: dict[int, asyncio.Lock] = {}


def _get_metadata_lock() -> asyncio.Lock:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.Lock()
    loop_id = id(loop)
    lock = _METADATA_LOCKS.get(loop_id)
    if lock is None:
        lock = asyncio.Lock()
        _METADATA_LOCKS[loop_id] = lock
    return lock


@loader.tds
class ManModule(loader.Module):
    """Module manager"""

    strings = {"name": "man"}

    def __init__(self):
        self.config = loader.ModuleConfig(
            loader.ConfigValue(
                "man_quote_media",
                True,
                lambda: "Send media in quotes",
                validator=loader.validators.Boolean(),
            ),
            loader.ConfigValue(
                "man_banner_url",
                "",
                lambda: "Banner image URL for inline preview",
                validator=loader.validators.String(),
            ),
            loader.ConfigValue(
                "man_invert_media",
                False,
                lambda: "Invert media colors",
                validator=loader.validators.Boolean(),
            ),
            loader.ConfigValue(
                "man_emoji_system_list",
                "▫️",
                lambda: "Emoji for system module list",
                validator=loader.validators.String(),
            ),
            loader.ConfigValue(
                "man_emoji_user_list",
                "▪️",
                lambda: "Emoji for user module list",
                validator=loader.validators.String(),
            ),
            loader.ConfigValue(
                "man_emoji",
                CUSTOM_EMOJI["crystal"],
                lambda: "Emoji for main inline panel",
                validator=loader.validators.String(),
            ),
            loader.ConfigValue(
                "man_emoji_no_command",
                "❔",
                lambda: "Emoji for no-command modules",
                validator=loader.validators.String(),
            ),
            loader.ConfigValue(
                "man_modules_per_page",
                10,
                lambda: "Module count per inline man page",
                validator=loader.validators.Integer(minimum=1, maximum=50),
            ),
            loader.ConfigValue(
                "man_emoji_author",
                CUSTOM_EMOJI["alembic"],
                lambda: "Emoji for module author",
                validator=loader.validators.String(),
            ),
            loader.ConfigValue(
                "man_emoji_bot",
                CUSTOM_EMOJI["bot"],
                lambda: "Emoji for inline commands",
                validator=loader.validators.String(),
            ),
            loader.ConfigValue(
                "man_emoji_error",
                CUSTOM_EMOJI["blocked"],
                lambda: "Emoji for errors",
                validator=loader.validators.String(),
            ),
        )

    # ──────────────────────────────────────────
    # Helpers
    # ──────────────────────────────────────────

    def _get_prefix(self) -> str:
        return self.get_prefix()

    @staticmethod
    def _make_thumb(url: str) -> InputWebDocument:
        return InputWebDocument(
            url=url,
            size=0,
            mime_type="image/jpeg",
            attributes=[DocumentAttributeImageSize(w=0, h=0)],
        )

    def _format_inline_cmds(self, inline_commands: list) -> str:
        emoji = self.config["man_emoji_bot"] or CUSTOM_EMOJI["bot"]
        text = ", ".join(
            f"{emoji} <code>{cmd}</code>" for cmd, _ in inline_commands[:3]
        )
        if len(inline_commands) > 3:
            text += f" (+{len(inline_commands) - 3})"
        return text

    def _add_inline_banner_preview(self, message_html: str) -> str:
        banner_url = self.config["man_banner_url"]
        quote_media = self.config["man_quote_media"]
        if not (
            quote_media
            and isinstance(banner_url, str)
            and banner_url.startswith(("http://", "https://"))
        ):
            return message_html
        return f'<a href="{escape(banner_url, quote=True)}">{ZERO_WIDTH_CHAR}</a>{message_html}'

    # ──────────────────────────────────────────
    # Hidden modules DB (via loader's get/set)
    # ──────────────────────────────────────────

    def _get_hidden_modules(self) -> list[str]:
        return self.get("hidden_modules", [])

    def _save_hidden_modules(self, hidden: list[str]) -> None:
        self.set("hidden_modules", hidden)

    # ──────────────────────────────────────────
    # Module metadata
    # ──────────────────────────────────────────

    def _get_module_obj(self, name: str) -> Any | None:
        """Return the live module object by name."""
        for mod in self.allmodules.modules:
            try:
                mod_name = mod.strings["name"]
            except (KeyError, AttributeError):
                mod_name = getattr(mod, "name", None)
            if mod_name == name:
                return mod
        return None

    def _gather_all_modules(
        self, show_hidden: bool, hidden: list[str]
    ) -> list[Any]:
        """Return list of live module objects, filtered by hidden list."""
        mods = []
        for mod in self.allmodules.modules:
            name = self._mod_display_name(mod)
            if not show_hidden and name in hidden:
                continue
            mods.append(mod)
        return mods

    @staticmethod
    def _mod_display_name(mod: Any) -> str:
        try:
            return mod.strings["name"]
        except (KeyError, AttributeError):
            return getattr(mod, "name", mod.__class__.__name__)

    def _is_core(self, mod: Any) -> bool:
        return getattr(mod, "__origin__", "").startswith("<core")

    def _get_module_commands(self, mod: Any) -> tuple[dict, list]:
        """Return (commands_dict, inline_handlers_list)."""
        commands = getattr(mod, "commands", {}) or {}
        inline = list((getattr(mod, "inline_handlers", {}) or {}).keys())
        return commands, inline

    # ──────────────────────────────────────────
    # Detail / search pages
    # ──────────────────────────────────────────

    async def _generate_detailed_page(
        self, search_term: str, show_hidden: bool = False
    ) -> str:
        search_lower = search_term.lower()
        hidden = self._get_hidden_modules()
        all_mods = self._gather_all_modules(show_hidden, hidden)

        # exact match
        for mod in all_mods:
            if self._mod_display_name(mod).lower() == search_lower:
                return self._build_module_detail(mod, hidden)

        # command match
        for mod in all_mods:
            cmds, _ = self._get_module_commands(mod)
            if any(search_lower in c.lower() for c in cmds):
                return self._build_module_detail(mod, hidden)

        # partial name match
        similar = [
            mod
            for mod in all_mods
            if search_lower in self._mod_display_name(mod).lower()
        ]

        main_emoji = self.config["man_emoji"] or CUSTOM_EMOJI["crystal"]
        error_emoji = self.config["man_emoji_error"] or CUSTOM_EMOJI["blocked"]

        if len(similar) == 1:
            return self._build_module_detail(similar[0], hidden)

        if similar:
            msg = f"{main_emoji} <b>Найдено модулей:</b>\n<blockquote expandable>"
            for mod in similar[:5]:
                name = self._mod_display_name(mod)
                cmds, _ = self._get_module_commands(mod)
                hidden_mark = f" {CUSTOM_EMOJI['eye_off']}" if name in hidden else ""
                if cmds:
                    cmd_text = ", ".join(
                        f"<code>{self._get_prefix()}{c}</code>"
                        for c in list(cmds.keys())[:2]
                    )
                    msg += f"<b>{name}</b>{hidden_mark}: {cmd_text}\n"
            msg += "</blockquote>"
            if len(similar) > 5:
                msg += f"... и ещё {len(similar) - 5} {CUSTOM_EMOJI['tot']}\n"
            msg += f"\n<blockquote><i>Точного совпадения не найдено</i> {CUSTOM_EMOJI['map']}</blockquote>"
        else:
            msg = f"<blockquote expandable>{error_emoji} Модуль не найден</blockquote>"
        return msg

    def _build_module_detail(self, mod: Any, hidden: list[str]) -> str:
        name = self._mod_display_name(mod)
        is_core = self._is_core(mod)
        commands, inline_handlers = self._get_module_commands(mod)

        version = ""
        if hasattr(mod, "__version__"):
            version = ".".join(map(str, mod.__version__))

        description = ""
        if mod.__doc__:
            import inspect
            description = inspect.getdoc(mod)

        module_emoji = self.config["man_emoji"] or CUSTOM_EMOJI["dna"]
        author_emoji = self.config["man_emoji_author"] or CUSTOM_EMOJI["alembic"]

        ver_str = f" <i>(v{version})</i>" if version else ""
        msg = f"<blockquote>{module_emoji} <b>{name}</b>{ver_str}</blockquote>\n"
        if description:
            msg += f"<blockquote expandable>{author_emoji} <i>{utils.escape_html(description)}</i></blockquote>\n\n"

        msg += "<blockquote expandable>"
        if commands:
            list_emoji = (
                self.config["man_emoji_system_list"]
                if is_core
                else self.config["man_emoji_user_list"]
            )
            lines = []
            for cmd, func in commands.items():
                import inspect as _inspect
                doc = (
                    utils.escape_html(_inspect.getdoc(func))
                    if func.__doc__
                    else f"{CUSTOM_EMOJI['confused']} Нет описания"
                )
                lines.append(
                    f"{list_emoji} <code>{self._get_prefix()}{cmd}</code> - <b>{doc}</b>"
                )
            msg += "\n".join(lines) + "\n"
        else:
            no_cmd_emoji = self.config["man_emoji_no_command"] or CUSTOM_EMOJI["snowflake"]
            msg += f"{no_cmd_emoji} Нет команд\n"
        msg += "</blockquote>"

        if inline_handlers:
            inline_emoji = self.config["man_emoji_bot"] or CUSTOM_EMOJI["bot"]
            bot_username = getattr(self.inline, "bot_username", "bot")
            import inspect as _inspect
            lines = []
            for iname in inline_handlers:
                func = (getattr(mod, "inline_handlers", {}) or {}).get(iname)
                doc = (
                    utils.escape_html(_inspect.getdoc(func))
                    if func and func.__doc__
                    else ""
                )
                if doc:
                    lines.append(
                        f"{inline_emoji} <code>@{bot_username} {iname}</code> - <b>{doc}</b>"
                    )
                else:
                    lines.append(
                        f"{inline_emoji} <code>@{bot_username} {iname}</code>"
                    )
            msg += "<blockquote expandable>" + "\n".join(lines) + "\n</blockquote>"

        if is_core:
            error_emoji = self.config["man_emoji_error"] or CUSTOM_EMOJI["blocked"]
            msg += f"\n<blockquote>{error_emoji} Это системный модуль.</blockquote>"

        return msg

    # ──────────────────────────────────────────
    # Paginated list
    # ──────────────────────────────────────────

    def _get_paginated_data(
        self,
        page: int,
        hidden_list: list[str] | None = None,
        show_hidden: bool = False,
    ) -> tuple[str, list]:
        if hidden_list is None:
            hidden_list = []

        def filter_mods(mods):
            if show_hidden:
                return mods
            return [m for m in mods if self._mod_display_name(m) not in hidden_list]

        all_mods = list(self.allmodules.modules)
        core_mods = sorted(
            filter_mods([m for m in all_mods if self._is_core(m)]),
            key=self._mod_display_name,
        )
        user_mods = sorted(
            filter_mods([m for m in all_mods if not self._is_core(m)]),
            key=self._mod_display_name,
        )

        per_page = max(1, min(50, int(self.config["man_modules_per_page"])))

        def chunks(lst):
            return [lst[i : i + per_page] for i in range(0, max(len(lst), 1), per_page)]

        core_chunks = chunks(core_mods)
        user_chunks = chunks(user_mods)
        total_pages = len(core_chunks) + len(user_chunks)
        page = max(0, min(page, total_pages - 1))

        emoji_man = self.config["man_emoji"] or CUSTOM_EMOJI["crystal"]

        def render_line(mod):
            name = self._mod_display_name(mod)
            is_core = self._is_core(mod)
            emoji = (
                self.config["man_emoji_system_list"]
                if is_core
                else self.config["man_emoji_user_list"]
            )
            commands, inline_cmds = self._get_module_commands(mod)
            hidden_mark = (
                f" {CUSTOM_EMOJI['eye_off']}"
                if (show_hidden and name in hidden_list)
                else ""
            )

            if commands:
                cmd_keys = list(commands.keys())
                cmd_text = ", ".join(
                    f"<code>{self._get_prefix()}{c}</code>" for c in cmd_keys[:3]
                )
                if len(cmd_keys) > 3:
                    cmd_text += f" (+{len(cmd_keys) - 3})"
                if inline_cmds:
                    cmd_text += f" {self._format_inline_cmds([(c, '') for c in inline_cmds])}"
                return f"{emoji} <b>{name}</b>{hidden_mark}: {cmd_text}\n"
            elif inline_cmds:
                return f"<b>{name}</b>{hidden_mark}: {self._format_inline_cmds([(c, '') for c in inline_cmds])}\n"
            else:
                no_cmd = self.config["man_emoji_no_command"] or CUSTOM_EMOJI["snowflake"]
                return f"{no_cmd} <b>{name}</b>{hidden_mark}: <i>Нет команд</i>\n"

        if page < len(core_chunks):
            chunk = core_chunks[page]
            page_label = f" ({page + 1}/{len(core_chunks)})" if len(core_chunks) > 1 else ""
            msg = f"{emoji_man} <b>Системные модули:</b> <code>{len(core_mods)}</code>{page_label}"
            msg += "<blockquote expandable>"
            for mod in chunk:
                msg += render_line(mod)
            msg += "</blockquote>"
        else:
            upage = page - len(core_chunks)
            chunk = user_chunks[upage] if upage < len(user_chunks) else []
            page_label = f" ({upage + 1}/{len(user_chunks)})" if len(user_chunks) > 1 else ""
            msg = f"{emoji_man} <b>Пользовательские модули (стр. {upage + 1}, всего: {len(user_mods)}):</b>{page_label}"
            msg += "<blockquote expandable>"
            for mod in chunk:
                msg += render_line(mod)
            msg += "</blockquote>"

        # pagination buttons in inline.form format: list of list of dicts
        buttons = []
        page_buttons = []

        prev_page = max(0, page - 1)
        next_page = min(total_pages - 1, page + 1)
        page_buttons.append({"text": "<", "callback": self._man_page_handler, "args": (prev_page,)})

        max_page_buttons = 7
        if total_pages <= max_page_buttons:
            for i in range(total_pages):
                text = "•" if i == page else str(i + 1)
                page_buttons.append({"text": text, "callback": self._man_page_handler, "args": (i,)})
        else:
            start_idx = max(0, page - 3)
            end_idx = min(total_pages, start_idx + max_page_buttons)
            if end_idx - start_idx < max_page_buttons:
                start_idx = max(0, end_idx - max_page_buttons)
            if start_idx > 0:
                page_buttons.append({"text": "1", "callback": self._man_page_handler, "args": (0,)})
                if start_idx > 1:
                    page_buttons.append({"text": "...", "callback": self._man_noop_handler})
            for i in range(start_idx, end_idx):
                text = "•" if i == page else str(i + 1)
                page_buttons.append({"text": text, "callback": self._man_page_handler, "args": (i,)})
            if end_idx < total_pages:
                if end_idx < total_pages - 1:
                    page_buttons.append({"text": "...", "callback": self._man_noop_handler})
                page_buttons.append({"text": str(total_pages), "callback": self._man_page_handler, "args": (total_pages - 1,)})

        page_buttons.append({"text": ">", "callback": self._man_page_handler, "args": (next_page,)})
        buttons.append(page_buttons)
        buttons.append([{"text": "❌ Закрыть", "callback": self._man_close_handler}])

        return msg, buttons

    @staticmethod
    def _convert_buttons(buttons: list) -> list:
        """Pass through — inline.form buttons are already in dict format."""
        return buttons

    # ──────────────────────────────────────────
    # Callback handlers (inline.form style)
    # ──────────────────────────────────────────

    async def _man_close_handler(self, call) -> None:
        await call.delete()

    async def _man_noop_handler(self, call) -> None:
        await call.answer()

    async def _man_page_handler(self, call, page: int = 0) -> None:
        try:
            page = int(page)
        except (ValueError, TypeError):
            page = 0
        try:
            hidden = self._get_hidden_modules()
            msg, buttons = self._get_paginated_data(page, hidden_list=hidden)
            await call.edit(
                msg,
                reply_markup=self._convert_buttons(buttons),
            )
        except Exception as e:
            await call.answer(f"Ошибка: {str(e)[:50]}", alert=True)

    # ──────────────────────────────────────────
    # Commands
    # ──────────────────────────────────────────

    @loader.command(
        ru_doc="[name] | Показать инфо о модуле или список модулей",
    )
    async def man(self, message: Message):
        """[name] | Show module info or list modules"""
        args = utils.get_args_raw(message)
        show_hidden = "-f" in args
        args = args.replace("-f", "").strip()

        if args:
            msg = await self._generate_detailed_page(args, show_hidden=show_hidden)
            await utils.answer(message, msg)
            return

        hidden = self._get_hidden_modules()
        msg, buttons = self._get_paginated_data(
            0,
            hidden_list=hidden,
            show_hidden=show_hidden,
        )

        banner_url = self.config["man_banner_url"]
        banner_url = banner_url if isinstance(banner_url, str) and banner_url.startswith(("http://", "https://")) else None

        form_kwargs = {
            "text": msg,
            "message": message,
            "reply_markup": buttons,
        }
        if banner_url:
            form_kwargs["photo"] = banner_url

        await self.inline.form(**form_kwargs)

    @loader.command(
        ru_doc="<name> | Скрыть модуль из списка man",
    )
    async def manhide(self, message: Message):
        """<name> | Hide module from man list"""
        module_name = utils.get_args_raw(message).strip()
        if not module_name:
            await utils.answer(message, "Укажи имя модуля: <code>.manhide имя</code>")
            return

        all_names = [self._mod_display_name(m) for m in self.allmodules.modules]
        if module_name not in all_names:
            matches = [n for n in all_names if module_name.lower() in n.lower()]
            if len(matches) == 1:
                module_name = matches[0]
            else:
                error_emoji = self.config["man_emoji_error"] or CUSTOM_EMOJI["blocked"]
                await utils.answer(
                    message,
                    f"{error_emoji} Модуль не найден.",
                    parse_mode="html",
                )
                return

        hidden = self._get_hidden_modules()
        if module_name in hidden:
            await utils.answer(
                message, f"Модуль <code>{module_name}</code> уже скрыт."
            )
            return

        hidden.append(module_name)
        self._save_hidden_modules(hidden)
        await utils.answer(
            message,
            f"Модуль скрыт:\n<code>{module_name}</code>",
            parse_mode="html",
        )

    @loader.command(
        ru_doc="<name> | Показать скрытый модуль в списке man",
    )
    async def manunhide(self, message: Message):
        """<name> | Unhide module in man list"""
        module_name = utils.get_args_raw(message).strip()
        if not module_name:
            await utils.answer(
                message, "Укажи имя модуля: <code>.manunhide имя</code>"
            )
            return

        hidden = self._get_hidden_modules()
        if module_name not in hidden:
            matches = [n for n in hidden if module_name.lower() in n.lower()]
            if len(matches) == 1:
                module_name = matches[0]
            else:
                await utils.answer(message, "Этот модуль не скрыт.")
                return

        hidden.remove(module_name)
        self._save_hidden_modules(hidden)
        await utils.answer(
            message,
            f"Модуль показан:\n<code>{module_name}</code>",
            parse_mode="html",
        )

    @loader.command(
        ru_doc="| Переадресует на .man",
    )
    async def help(self, message: Message):
        """| Redirects to .man"""
        await utils.answer(
            message,
            f"<b>Используй</b> <code>{self._get_prefix()}man</code>",
            parse_mode="html",
        )
