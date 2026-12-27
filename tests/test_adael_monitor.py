"""Offline tests with simulated GitHub responses. No token or network needed."""
import sys
from pathlib import Path
from datetime import datetime, timezone
from unittest import TestCase, mock, main
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import adael_monitor as m

def page(has_next=False,cursor=None):
    return {"hasNextPage":has_next,"endCursor":cursor}

def lang(name,size,has_next=False,cursor=None):
    return {"edges":[{"node":{"name":name},"size":size}],"pageInfo":page(has_next,cursor)}

class MonitorTests(TestCase):
    def test_demo_valid_xml_and_marked(self):
        demo=m.demo_data()
        svg=m.render(demo)
        root=ElementTree.fromstring(svg)
        self.assertEqual(root.tag,"{http://www.w3.org/2000/svg}svg")
        self.assertIn("DEMO · DATOS SIMULADOS",svg)
        self.assertEqual(demo["contributions"],sum(d["contributionCount"] for w in demo["weeks"] for d in w["contributionDays"]))
        self.assertEqual(sum(len(w["contributionDays"]) for w in demo["weeks"]),365)

    def test_graphql_pagination_and_language_sum(self):
        def request(query, variables):
            if query == m.PROFILE_QUERY:
                self.assertEqual(variables["from"],"2025-12-27T00:00:00Z")
                return {"user":{"login":"Adael-Labs","contributionsCollection":{
                    "totalPullRequestContributions":3,"totalIssueContributions":2,
                    "contributionCalendar":{"totalContributions":7,"weeks":[{"contributionDays":[
                        {"date":"2026-12-26","weekday":6,"contributionCount":7}]}]}}}}
            if query == m.REPOS_QUERY:
                if variables["after"] is None:
                    nodes=[{"id":"R1","languages":lang("Python",50,True,"L2")}]
                    info=page(True,"R2")
                else:
                    self.assertEqual(variables["after"],"R2")
                    nodes=[{"id":"R2","languages":lang("Python",25)}]
                    info=page()
                return {"user":{"repositories":{"totalCount":2,"nodes":nodes,"pageInfo":info}}}
            self.assertEqual(query,m.LANG_QUERY)
            self.assertEqual(variables,{"id":"R1","after":"L2"})
            return {"node":{"languages":lang("Kotlin",25)}}
        data=m.collect("Adael-Labs",request,datetime(2026,12,26,12,tzinfo=timezone.utc))
        self.assertEqual(data["repositories"],2)
        self.assertEqual(data["languages"],{"Python":75,"Kotlin":25})
        self.assertEqual((data["contributions"],data["pull_requests"],data["issues"]),(7,3,2))
        svg=m.render(data)
        self.assertIn("75.0%",svg)
        self.assertIn("25.0%",svg)
        self.assertNotIn("DEMO",svg)

    def test_escapes_xml(self):
        d=m.demo_data()
        d["login"]='A<&"'
        d["languages"]={"C<&":5}
        svg=m.render(d)
        self.assertIn("C&lt;&amp;",svg)
        ElementTree.fromstring(svg)

    def test_no_activity(self):
        d=m.demo_data()
        d.update(weeks=[],languages={},contributions=0)
        svg=m.render(d)
        self.assertIn("Sin datos de lenguajes disponibles",svg)
        ElementTree.fromstring(svg)

    def test_language_other_and_zero(self):
        d=m.demo_data()
        d["languages"]={str(i):10 for i in range(7)}
        d["languages"]["Zero"]=0
        svg=m.render(d)
        self.assertIn("Otros",svg)
        self.assertIn("28.6%",svg)
        self.assertNotIn(">Zero<",svg)

    def test_bad_pagination(self):
        with self.assertRaises(RuntimeError):
            m.next_cursor(page(True,"same"),{"same"})

    def test_missing_token_preserves_existing(self):
        with TemporaryDirectory() as tmp:
            out=Path(tmp)/"adael-monitor.svg"
            out.write_text("previous")
            with mock.patch.dict("os.environ",{},clear=True), mock.patch("sys.argv",["monitor","--output",str(out)]):
                self.assertEqual(m.main(),1)
            self.assertEqual(out.read_text(),"previous")

    def test_demo_cannot_replace_production(self):
        with mock.patch("sys.argv",["monitor","--demo","--output","assets/adael-monitor.svg"]):
            with self.assertRaises(SystemExit) as error:
                m.main()
            self.assertEqual(error.exception.code,2)

if __name__=="__main__":
    main()
