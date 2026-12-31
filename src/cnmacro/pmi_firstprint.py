"""NBS PMI release first prints; calendar-gated and fail closed on ambiguity."""
from datetime import datetime
from html.parser import HTMLParser
import re
from urllib.parse import urljoin, urlparse

from .firstprint import _Anchors, LISTINGS

PMI_METRICS = frozenset({
    'cn_pmi_mfg', 'cn_pmi_nonmfg', 'cn_pmi_services', 'cn_pmi_construction',
    'cn_pmi_composite', 'cn_pmi_new_orders', 'cn_pmi_new_export_orders',
    'cn_pmi_output_price',
})

class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
    def handle_data(self, data):
        self.parts.append(data)


def _one(text, pattern, metric):
    found = {float(x) for x in re.findall(pattern, text)}
    if len(found) != 1 or not 0 <= next(iter(found)) <= 100:
        raise ValueError(f'PMI release ambiguous or missing {metric}: {found}')
    return found.pop()


def parse_pmi(page, period):
    """Read labelled release text and the manufacturing-specific detailed table."""
    from . import ingest
    p = _Text()
    p.feed(page)
    text = re.sub(r'\s+', '', ''.join(p.parts))
    month = str(int(period[5:7]))
    patterns = {
        'cn_pmi_mfg': rf'{month}月份，制造业采购经理指数（PMI）为(\d+(?:\.\d+)?)%',
        'cn_pmi_nonmfg': rf'{month}月份，非制造业商务活动指数为(\d+(?:\.\d+)?)%',
        'cn_pmi_construction': r'建筑业商务活动指数为(\d+(?:\.\d+)?)%',
        'cn_pmi_services': r'服务业商务活动指数为(\d+(?:\.\d+)?)%',
        'cn_pmi_composite': rf'{month}月份，综合PMI产出指数为(\d+(?:\.\d+)?)%',
    }
    values = {mid: _one(text, pattern, mid) for mid, pattern in patterns.items()}
    cells = ingest._Cells()
    cells.feed(page)
    date_label = f'{period[:4]}年{month}月'
    specs = [({'新出口订单', '出厂价格', '采购量'}, {'cn_pmi_new_export_orders': '新出口订单', 'cn_pmi_output_price': '出厂价格'}),
             ({'PMI', '生产', '新订单', '原材料库存'}, {'cn_pmi_new_orders': '新订单'})]
    # Table 1 uses a two-level header in NBS pages, so identify its new-orders
    # column by the unique subheader and the row width instead of fixed positions.
    for required, fields in specs:
        matches = {mid: set() for mid in fields}
        for i, row in enumerate(cells.rows):
            row = [re.sub(r'\s+', '', c) for c in row]
            if '新出口订单' in required:
                if not required.issubset(set(row)):
                    continue
                positions = {mid: row.index(label) for mid, label in fields.items()}
                width = len(row)
            else:
                if not {'生产', '新订单', '原材料库存'}.issubset(set(row)):
                    continue
                # The upper header contains the row-spanning PMI and date cells.
                positions = {'cn_pmi_new_orders': row.index('新订单') + 2}
                width = len(row) + 2
            for data in cells.rows[i + 1:]:
                if not data:
                    continue
                cleaned = [re.sub(r'\s+', '', c) for c in data]
                if cleaned[0] == date_label:
                    if len(cleaned) != width:
                        raise ValueError('PMI table width changed')
                    for mid, pos in positions.items():
                        v = float(cleaned[pos])
                        if not 0 <= v <= 100:
                            raise ValueError('PMI outside valid range')
                        matches[mid].add(v)
                    break
                if re.fullmatch(r'\d{4}年\d{1,2}月', cleaned[0]) is None:
                    break
        for mid, found in matches.items():
            if len(found) != 1:
                raise ValueError(f'PMI table ambiguous or missing {mid}: {found}')
            values[mid] = found.pop()
    return values


def pmi_release_rows(ms, held, calendar, got):
    from . import ingest
    now = datetime.fromisoformat(got.replace('Z', '+00:00'))
    wanted = {}
    for m in ms:
        if m.metric_id not in PMI_METRICS:
            continue
        eligible = sorted((period, released[:10]) for (mid, period), (released, _) in calendar.items()
                          if mid == m.metric_id and datetime.fromisoformat(released.replace('Z', '+00:00')) <= now
                          and (not held.get(mid) or period > held[mid]))
        if eligible:
            wanted[m.metric_id] = eligible[-1]
    if not wanted:
        return []
    rows = []
    for period, day in sorted(set(wanted.values())):
        title = re.compile(rf'{period[:4]}年0?{int(period[5:])}月份?中国采购经理指数运行情况')
        urls = []
        for listing in LISTINGS:
            p = _Anchors()
            p.feed(ingest._get(listing).decode('utf-8'))
            for href, name in p.items:
                url = urljoin(listing, href)
                u = urlparse(url)
                if (title.search(name) and u.scheme == 'https' and u.netloc == 'www.stats.gov.cn'
                    and re.search(r'/sj/(?:zxfb|zxfbhjd)/\d{6}/t' + day.replace('-', '') + r'_\d+\.html$', u.path)):
                    urls.append(url)
        if not urls:
            raise ValueError(f'official PMI article not found for {period}')
        all_values = [parse_pmi(ingest._get(url).decode('utf-8'), period) for url in dict.fromkeys(urls)]
        if any(v != all_values[0] for v in all_values[1:]):
            raise ValueError('official PMI articles disagree')
        for mid, pair in wanted.items():
            if pair != (period, day):
                continue
            r = ingest.row(mid, period, all_values[0][mid], 'NBS', urls[0], 'public',
                           retrieved_at=got, calendar=calendar, limitation_if_unknown='')
            r['limitation'] = 'NBS official first print; portal revision may follow'
            rows.append(r)
    return rows
