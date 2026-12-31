import unittest
from types import SimpleNamespace
from unittest.mock import patch
from cnmacro import ingest
from cnmacro.pmi_firstprint import parse_pmi, pmi_release_rows, PMI_METRICS

ARTICLE = '''<p>12月份，制造业采购经理指数（PMI）为49.5%</p>
<p>12月份，非制造业商务活动指数为50.0%</p>
<p>建筑业商务活动指数为48.8%，服务业商务活动指数为50.2%</p>
<p>12月份，综合PMI产出指数为50.4%</p>
<table><tr><td></td><td>PMI</td></tr><tr><td>生产</td><td>新订单</td><td>原材料库存</td><td>从业人员</td><td>供应商配送时间</td></tr>
<tr><td>2026年12月</td><td>49.5</td><td>51.2</td><td>49.3</td><td>47.6</td><td>48.2</td><td>50.2</td></tr></table>
<table><tr><td></td><td>新出口订单</td><td>进口</td><td>采购量</td><td>主要原材料购进价格</td><td>出厂价格</td><td>产成品库存</td><td>在手订单</td><td>生产经营活动预期</td></tr>
<tr><td>2026年12月</td><td>48.5</td><td>46.5</td><td>48.4</td><td>47.1</td><td>45.2</td><td>47.5</td><td>44.4</td><td>53.1</td></tr></table>'''
URL = 'https://www.stats.gov.cn/sj/zxfb/202612/t20261231_1966220.html'
LIST = '<a href="' + URL + '" title="2026年12月中国采购经理指数运行情况">release</a>'

class TestPMI(unittest.TestCase):
    def test_eight_values_and_duplicate_page(self):
        values = parse_pmi(ARTICLE * 2, '2026-12')
        self.assertEqual(values, dict(cn_pmi_mfg=49.5, cn_pmi_nonmfg=50.0,
            cn_pmi_services=50.2, cn_pmi_construction=48.8, cn_pmi_composite=50.4,
            cn_pmi_new_orders=49.3, cn_pmi_new_export_orders=48.5, cn_pmi_output_price=45.2))
    def test_conflicting_duplicate_rejected(self):
        with self.assertRaises(ValueError):
            parse_pmi(ARTICLE + ARTICLE.replace('出厂价格</td>', '出厂价格</td>').replace('<td>45.2</td>', '<td>44.2</td>'), '2026-12')
    def test_calendar_and_idempotence(self):
        metrics = [SimpleNamespace(metric_id=m) for m in PMI_METRICS]
        calendar = {(m, '2026-12'): ('2026-12-31T09:30:00+08:00', '') for m in PMI_METRICS}
        def get(url):
            return (ARTICLE if url == URL else LIST).encode()
        with patch.object(ingest, '_get', side_effect=get):
            self.assertEqual(pmi_release_rows(metrics, {}, calendar, '2026-12-31T01:29:00+00:00'), [])
            rows = pmi_release_rows(metrics, {}, calendar, '2026-12-31T02:00:00+00:00')
            self.assertEqual(len(rows), 8)
            self.assertTrue(all(r['source_code'] == URL and r['release_date_basis'] == 'official_calendar' for r in rows))
            self.assertEqual(pmi_release_rows(metrics, {m: '2026-12' for m in PMI_METRICS}, calendar, '2026-12-31T02:00:00+00:00'), [])

if __name__ == '__main__':
    unittest.main()
