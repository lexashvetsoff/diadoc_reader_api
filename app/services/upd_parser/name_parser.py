import re
from dataclasses import dataclass
from datetime import date, datetime

from app.services.batch_expiry import split_batch_expiry_country


@dataclass(slots=True, frozen=True)
class ParsedProductName:
    raw_name: str
    name: str
    series: str | None = None
    expiration_date: date | str | None = None


class ProductNameParser:
    """Извлечение серии/срока действия, встроенных в название продукта."""
    _MULTILINE_BATCH_EXPIRY_PATTERN = re.compile(
        r"""
        (?:\r?\n)[ \t]*
        (?P<supplier_id>\d{6,14})[ \t]*
        (?:\r?\n)[ \t]*
        (?:\r?\n[ \t]*)?
        (?P<series>[A-Za-zА-Яа-я0-9/-]{3,32})[ \t]+
        (?P<date>\d{2}\.\d{2}\.(?:\d{4}|\d{2}))
        [ \t]*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _NESTED_MONTH_2D_PATTERN = re.compile(
        r"""
        \s*\(
            \s*(?P<series>[A-Za-zА-Яа-я0-9/-]{3,32})
            \s+\(\s*(?P<month>0[1-9]|1[0-2])\.(?P<year>\d{4})\s*\)
            \s+\(\s*2\s*D\s*[-–—]?\s*код\s*\)
            \s*
        \)\s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _NESTED_AUX_MONTH_PATTERN = re.compile(
        r"""
        \s*
        \(
            \s*(?P<series>[^()]+?)\s*
            \(
                \s*(?P<aux>[^,()]+?)\s*,\s*
                (?P<month>\d{2}\.\d{4})
                \s*
            \)
            \s*
            (?:
                \(\s*2\s*D\s*[-–—]?\s*код\s*\)
            )?
            \s*
        \)
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )
    
    _PAREN_SERIES_FROM_TO_PATTERN = re.compile(
        r"""
        \s*
        \(
            \s*(?P<series>[^()]+?)\s+
            от\s+(?P<from_date>\d{2}\.\d{2}\.(?:\d{2}|\d{4}))\s+
            до\s+(?P<date>\d{2}\.\d{2}\.(?:\d{2}|\d{4}))
            \s*
        \)
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _NESTED_TECH_PATTERN = re.compile(
        r"""
        \s*
        \(
            \s*(?P<series>[^()]+?)\s*
            \(\s*(?P<date>\d{2}\.\d{2}\.\d{4})\s*\)
            \s*
            (?:
                \(\s*2\s*D\s*[-–—]?\s*код\s*\)
            )?
            \s*
        \)
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _TRAILING_SERIES_DATE_PATTERN = re.compile(
        r"""
        ,\s*
        (?P<series>[A-Za-zА-Яа-я0-9()\-]{3,32})
        \s*,\s*
        (?P<date>\d{2}\.\d{2}\.(?:\d{2}|\d{4}))
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _TRAILING_COMMA_SERIES_PATTERN = re.compile(
        r"""
        ,\s*
        (?P<series>[A-Za-zА-Яа-я0-9()\-]{5,16})
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _PAREN_SERIES_TO_DATE_AUX_PATTERN = re.compile(
        r"""
        \s*
        \(
            \s*(?P<series>[A-Za-zА-Яа-я0-9()\-]+)
            \s+до\s+
            (?P<date>\d{2}\.\d{2}\.\d{4})
            \s*
            \(\s*(?P<aux>[A-Za-zА-Яа-я0-9\-]+)\s*\)
            \s*
        \)
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _PAREN_SERIES_MONTH_YEAR_PATTERN = re.compile(
        r"""
        \s*\(
            \s*(?P<series>[A-Za-zА-Яа-я0-9-]{3,32})
            \s+(?:годен\s+до|срок\s+годности)\s*
            (?P<month>0[1-9]|1[0-2])\s*[/.]\s*(?P<year>\d{4})
            \s*
        \)\s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _PAREN_SERIES_TO_SHORT_OR_LONG_DATE_PATTERN = re.compile(
        r"""
        \s*\(
            \s*(?P<series>[A-Za-zА-Яа-я0-9/-]{3,32})
            \s+до\s+
            (?P<date>\d{2}\.\d{2}\.(?:\d{2}|\d{4}))
            \s*
        \)\s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _PAREN_SERIES_TO_DATE_PATTERN = re.compile(
        r"""
        \s*
        \(
            \s*(?P<series>[A-Za-zА-Яа-я0-9()\-]+)
            \s+до\s+
            (?P<date>\d{2}\.\d{2}\.\d{4})
            \s*
        \)
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _PAREN_BATCH_CERTIFICATE_PATTERN = re.compile(
        r"""
        \s*\(\s*
        (?P<series>[A-Za-zА-Яа-я0-9/-]{5,32})\*?\s*,\s*
        подтверждение\s+соответствия\s+№\s*[^;()]+\s*;\s*
        [cс]ертификат\s+производителя\s+№\s*(?P=series)\s+
        от\s+(?P<certificate_date>\d{2}\.\d{2}\.\d{4})
        \s*\)\s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _PAREN_MANUFACTURER_SHORT_BATCH_PATTERN = re.compile(
        r"\s*,\s*\([^()]{4,}\)\s*,\s*\(\s*(?P<series>[A-Za-zА-Яа-я0-9][A-Za-zА-Яа-я0-9/-]{3,30}[A-Za-zА-Яа-я0-9])\s*\)\s*$",
        re.IGNORECASE,
    )

    _PAREN_BARE_BATCH_PATTERN = re.compile(
        r"\s*\(\s*(?P<series>[A-Za-zА-Яа-я0-9][A-Za-zА-Яа-я0-9/-]{4,30}[A-Za-zА-Яа-я0-9])\s*\)\s*$",
        re.IGNORECASE,
    )

    _PAREN_SERIES_ONLY_PATTERN = re.compile(
        r"""
        \s*
        \(
            \s*(?:серия|сер\.?)\s+
            (?P<series>[A-Za-zА-Яа-я0-9()\-]+)
            \s*
        \)
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _SERIES_ONLY_PATTERN = re.compile(
        r"""
        \s+
        (?:серия|сер\.?)\s+
        (?P<series>[A-Za-zА-Яа-я0-9()\-]+)
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _PAREN_SERIES_DATE_COUNTRY_PATTERN = re.compile(
        r"""
        \s*
        \(
            \s*(?P<series>[^,()]+?)\s*,
            \s*(?P<date>\d{2}\.\d{2}\.\d{4})\s*,
            \s*(?P<country>[^()]+?)\s*
        \)
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _PAREN_PATTERN = re.compile(
        r"\(\s*(?P<series>[^(),]+?)\s*,\s*"
        r"(?P<date>\d{2}\.\d{2}\.(?:\d{4}|\d{2}))\s*\)\s*$",
        re.IGNORECASE,
    )

    _PAREN_SERIES_SEMICOLON_TO_DATE_PATTERN = re.compile(
        r"""
        \s*
        \(
            \s*(?:серия|сер\.?)\s+
            (?P<series>[A-Za-zА-Яа-я0-9()\-/]+)
            \s*;\s*
            до\s+
            (?P<date>\d{2}\.\d{2}\.\d{4})
            \s*
        \)
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _PAREN_TEXT_NO_SEPARATOR_PATTERN = re.compile(
        r"""
        \s*
        \(
            \s*(?:серия|сер\.?)\s+
            (?P<series>[A-Za-zА-Яа-я0-9()\-]+)
            \s+
            (?:
                годен\s+до
                |
                срок\s+годности
            )
            \s*
            (?P<date>\d{2}\.\d{2}\.\d{4})
            \s*
        \)
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _TEXT_SERIES_COMMA_TO_DATE_PATTERN = re.compile(
        r"""
        \s*,?\s+
        (?:серия|сер\.?)\s+
        (?P<series>[A-Za-zА-Яа-я0-9()\-]+)
        \s*[,;]\s*
        до\s+
        (?P<date>\d{2}\.\d{2}\.(?:\d{2}|\d{4}))
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _PAREN_TEXT_PATTERN = re.compile(
        r"""
        \s*
        \(
            \s*(?:серия|сер\.?)\s+
            (?P<series>.+?)
            \s*[,;]\s*
            (?:
                годен\s+до
                |
                срок\s+годности
            )
            \s*
            (?P<date>\d{2}\.\d{2}\.\d{4})
            \s*
        \)
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    _TEXT_PATTERN = re.compile(
        r"""
        \s*,?\s*
        (?:серия|сер\.?)\s*
        (?P<series>[^,;]+?)
        \s*[,;]\s*
        (?:
            годен\s+до
            |
            срок\s+годности
        )
        \s*
        (?P<date>\d{2}\.\d{2}\.\d{4})
        \s*$
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    def parse(self, raw_name: str | None) -> ParsedProductName:
        raw = (raw_name or "").strip()

        country_suffix = re.search(r"\s*\(([^()]*)\)\s*$", raw)
        if country_suffix:
            series, expiry = split_batch_expiry_country(country_suffix.group(1))
            if series and expiry:
                return ParsedProductName(
                    raw_name=raw,
                    name=raw[:country_suffix.start()].rstrip(" ,;"),
                    series=series,
                    expiration_date=datetime.strptime(expiry, "%d.%m.%Y").date(),
                ) 

        match = self._PAREN_BATCH_CERTIFICATE_PATTERN.search(raw)
        if match:
            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;"),
                series=match.group("series"),
                expiration_date=None,
            )

        match = self._MULTILINE_BATCH_EXPIRY_PATTERN.search(raw)
        if match:
            raw_expiry = match.group("date")
            date_format = "%d.%m.%Y" if len(raw_expiry.rsplit(".", 1)[-1]) == 4 else "%d.%m.%y"
            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;\r\n"),
                series=match.group("series"),
                expiration_date=datetime.strptime(raw_expiry, date_format).date(),
            )

        match = self._TEXT_SERIES_COMMA_TO_DATE_PATTERN.search(raw)
        if match:
            raw_expiry = match.group("date")
            date_format = "%d.%m.%Y" if len(raw_expiry.rsplit(".", 1)[-1]) == 4 else "%d.%m.%y"
            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;"),
                series=match.group("series"),
                expiration_date=datetime.strptime(raw_expiry, date_format).date(),
            )

        # Форма "месяц-год" обрабатывается отдельно, поскольку преобразование
        # "03.2029" в дату привело бы к созданию неизвестного дня.
        match = self._PAREN_SERIES_FROM_TO_PATTERN.search(raw)
        if match:
            raw_expiry = match.group("date")
            date_format = "%d.%m.%Y" if len(raw_expiry.rsplit(".", 1)[-1]) == 4 else "%d.%m.%y"
            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;"),
                series=re.sub(r"(?i)^(?:серия|сер\.?)\s*[:№-]?\s*", "", match.group("series")).strip(" ,;") or None,
                expiration_date=datetime.strptime(raw_expiry, date_format).date(),
            )

        match = self._NESTED_MONTH_2D_PATTERN.search(raw)
        if match:
            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;"),
                series=match.group("series"),
                expiration_date=f"{match.group('month')}.{match.group('year')}",
            )

        # Форма месяца-года обрабатывается отдельно, поскольку преобразование 
        # "03.2029" для даты сфабриковал бы неизвестный день.
        match = self._NESTED_AUX_MONTH_PATTERN.search(raw)
        if match:
            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;"),
                series=match.group("series").strip(" ,;") or None,
                expiration_date=match.group("month"),
            )

        match = self._PAREN_SERIES_MONTH_YEAR_PATTERN.search(raw)
        if match:
            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;"),
                series=match.group("series"),
                expiration_date=f"{match.group('month')}.{match.group('year')}",
            )

        match = self._PAREN_SERIES_TO_DATE_AUX_PATTERN.search(raw)
        if match:
            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;"),
                series=match.group("series").strip(" ,;") or None,
                expiration_date=datetime.strptime(
                    match.group("date"), "%d.%m.%Y"
                ).date(),
            )

        match = self._PAREN_SERIES_TO_SHORT_OR_LONG_DATE_PATTERN.search(raw)
        if match:
            raw_expiry = match.group("date")
            date_format = "%d.%m.%Y" if len(raw_expiry.rsplit(".", 1)[-1]) == 4 else "%d.%m.%y"
            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;"),
                series=match.group("series"),
                expiration_date=datetime.strptime(raw_expiry, date_format).date(),
            )

        match = self._PAREN_SERIES_TO_DATE_PATTERN.search(raw)
        if match:
            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;"),
                series=match.group("series").strip(" ,;") or None,
                expiration_date=datetime.strptime(
                    match.group("date"), "%d.%m.%Y"
                ).date(),
            )

        match = self._PAREN_SERIES_ONLY_PATTERN.search(raw)
        if match:
            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;"),
                series=match.group("series").strip(" ,;") or None,
                expiration_date=None,
            )

        match = self._PAREN_MANUFACTURER_SHORT_BATCH_PATTERN.search(raw)
        if match:
            series = match.group("series")
            if any(ch.isdigit() for ch in series) and not re.fullmatch(r"\d{4}", series):
                batch_start = raw.rfind("(", match.start(), match.end())
                return ParsedProductName(
                    raw_name=raw,
                    name=raw[:batch_start].rstrip(" ,;"),
                    series=series,
                    expiration_date=None,
                )

        match = self._PAREN_BARE_BATCH_PATTERN.search(raw)
        if match:
            series = match.group("series")
            if any(ch.isdigit() for ch in series) and not re.fullmatch(r"\d{4}", series):
                return ParsedProductName(
                    raw_name=raw,
                    name=raw[:match.start()].rstrip(" ,;"),
                    series=series,
                    expiration_date=None,
                )

        match = self._SERIES_ONLY_PATTERN.search(raw)
        if match:
            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;"),
                series=match.group("series").strip(" ,;") or None,
                expiration_date=None,
            )

        match = self._TRAILING_SERIES_DATE_PATTERN.search(raw)
        if match:
            raw_expiry = match.group("date")
            date_format = "%d.%m.%Y" if len(raw_expiry.rsplit(".", 1)[-1]) == 4 else "%d.%m.%y"
            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;"),
                series=match.group("series").strip(" ,;") or None,
                expiration_date=datetime.strptime(raw_expiry, date_format).date(),
            )

        match = self._TRAILING_COMMA_SERIES_PATTERN.search(raw)
        if match:
            series = match.group("series").strip(" ,;")
            if re.fullmatch(r"\(\d{1,4}\)", series):
                pass
            elif any(ch.isdigit() for ch in series):
                return ParsedProductName(
                    raw_name=raw,
                    name=raw[:match.start()].rstrip(" ,;"),
                    series=series or None,
                    expiration_date=None,
                )

        for pattern in (
            self._NESTED_TECH_PATTERN,
            self._PAREN_SERIES_DATE_COUNTRY_PATTERN,
            self._PAREN_SERIES_SEMICOLON_TO_DATE_PATTERN,
            self._PAREN_TEXT_NO_SEPARATOR_PATTERN,
            self._PAREN_TEXT_PATTERN,
            self._TEXT_PATTERN,
            self._PAREN_PATTERN,
        ):
            match = pattern.search(raw)
            if not match:
                continue

            return ParsedProductName(
                raw_name=raw,
                name=raw[:match.start()].rstrip(" ,;"),
                series=match.group("series").strip(" ,;") or None,
                expiration_date=datetime.strptime(
                    match.group("date"),
                    "%d.%m.%Y" if len(match.group("date").rsplit(".", 1)[-1]) == 4 else "%d.%m.%y",
                ).date(),
            )

        return ParsedProductName(
            raw_name=raw,
            name=raw,
            series=None,
            expiration_date=None,
        )
