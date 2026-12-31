"""Offline regression suite. No generated code is run on the host."""
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import nexus5_core as n

APP = "def add(a,b): return a-b\n"
FIX = "def add(a,b): return a+b\n"
TEST = """import unittest, main
class Examples(unittest.TestCase):
    def test_sum(self): self.assertEqual(main.add(2,3),5)
"""
FAIL = (False,"FAIL: test_sum (test_main.Examples.test_sum)\nAssertionError: -1 != 5")
PASS = (True,"Ran 1 test\nOK")

class Regression(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name,val in [("DB",Path(folder.name)/"test.sqlite3"),("docker_ready",lambda:"")]:
            p=patch.object(n,name,val)
            p.start()
            self.addCleanup(p.stop)
        self.job=n.new("Add two integers",sound=False)
        self.job.update(phase=3,parts=["Plan",APP,TEST,"",""])

    def test_faulty_implementation(self):
        with patch.object(n,"sandbox",side_effect=[FAIL,PASS]) as box, patch.object(n,"ask",return_value=FIX), patch.object(n,"diagnose",return_value=dict(cause="implementation",evidence="Wrong sign",action="Add")):
            n.process(self.job)
        self.assertEqual(self.job["status"],"Passed")
        self.assertEqual(self.job["original"],APP)
        self.assertEqual(self.job["parts"][1],FIX)
        self.assertEqual([x.args[1] for x in box.call_args_list],[TEST,TEST])

    def test_disputed_test_keeps_both_files(self):
        with patch.object(n,"sandbox",return_value=FAIL),patch.object(n,"ask",return_value=FIX):
            n.process(self.job)
        self.assertEqual(self.job["status"],"Review")
        self.assertEqual(self.job["parts"][1:3],[APP,TEST])
        self.assertIn("possible test conflict",str(self.job["verdicts"]))

    def test_second_draft_crashes_on_disputed_case(self):
        error=(False,"ERROR: test_sum (test_main.Examples.test_sum)\\nTypeError")
        with patch.object(n,"sandbox",side_effect=[FAIL,error]),patch.object(n,"ask",return_value=FIX):
            n.process(self.job)
        self.assertEqual(self.job["status"],"Review")
        self.assertIn("inconclusive",self.job["crosscheck"])
        self.assertEqual(self.job["parts"][1:3],[APP,TEST])

    def test_uncertain_even_if_draft_passes(self):
        with patch.object(n,"sandbox",side_effect=[FAIL,PASS]),patch.object(n,"ask",return_value=FIX),patch.object(n,"diagnose",return_value=dict(cause="unclear",action="Review",evidence="Ambiguous")):
            n.process(self.job)
        self.assertEqual(self.job["status"],"Review")
        self.assertEqual(self.job["parts"][1],APP)

    def test_export_integrity(self):
        with patch.object(n,"sandbox",return_value=PASS): n.process(self.job)
        saved=n.load(self.job["id"])
        with zipfile.ZipFile(io.BytesIO(n.export(saved))) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()),set(n.FILES+["TEST_RESULTS.txt"]))
        saved["parts"][2]+="\n"
        with self.assertRaises(ValueError): n.export(saved)

    def test_draft_does_not_execute(self):
        self.job["auto"]=False
        with patch.object(n,"sandbox") as box:
            n.process(self.job)
            box.assert_not_called()
        self.assertEqual(self.job["status"],"Draft")

    def test_revision_keeps_parent(self):
        n.save(self.job)
        child=n.fork(self.job,FIX,TEST)
        n.save(child)
        self.assertEqual(len(n.history()),2)
        self.assertEqual(n.load(child["parent"])["parts"][1],APP)

    def test_empty_suite_rejected(self):
        with self.assertRaises(ValueError): n.validate("import main\n",2)

    def test_docker_offline(self):
        with patch.object(n,"docker_ready",return_value="Docker offline"),patch.object(n,"sandbox") as box:
            n.process(self.job)
            box.assert_not_called()
        self.assertEqual(self.job["status"],"Error")
        self.assertEqual(self.job["phase"],3)
        with self.assertRaises(ValueError): n.export(self.job)

    def test_feature_gate(self):
        j=n.new("Add",advisers=2,sound=False)
        with patch.object(n,"consult",return_value=("Suggested",[])),patch.object(n,"stage") as stage:
            n.process(j)
            stage.assert_not_called()
        self.assertEqual(j["status"],"Choose")
        self.assertEqual(len(j["notes"]),3)


class Bundles(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        p=patch.object(n,"DB",Path(folder.name)/"qa.db")
        p.start()
        self.addCleanup(p.stop)
        self.site=n.targets.render(dict(brand="College",headline="Hello",intro="Welcome",tagline="Test",collection="News",about="Students",skin="night",
                cards=[dict(title="Event",summary="Short",detail="Demo") for i in range(3)]))

    def test_filename_noise(self):
        self.assertEqual(n.source("test_main.py\nimport unittest\n"),"import unittest\n")

    def test_all_python_targets(self):
        for kind in n.targets.TARGETS[1:]:
            files=n.targets.python_files(kind,"Example",FIX,TEST)
            self.assertTrue(set(files)<=n.targets.FIXED)
            for filename,src in files.items():
                if filename.endswith(".py"): compile(src,filename,"exec")
            if kind=="Web app":
                self.assertIn("server.py",files)
                self.assertIn("name",files["app.js"])
            if kind!="Python function": self.assertIn("cli.py",files)

    def test_archive_names(self):
        with self.assertRaises(ValueError): n.package({"../outside.py":"invalid"})

    @unittest.skipUnless(n.shutil.which("node"),"Node required")
    def test_checks(self):
        self.assertEqual(n.targets.web_checks(self.site),[])
        self.site["index.html"]+='<a href="lost.html">Broken</a>'
        self.site["app.js"]+="document.getElementById('missing');"
        problems=n.targets.web_checks(self.site)
        self.assertIn("Broken local link",str(problems))
        self.assertIn("missing #missing",str(problems))
        self.site["app.js"]="const x = ;"
        self.assertIn("JS syntax",str(n.targets.web_checks(self.site)))

    @unittest.skipUnless(n.shutil.which("node"),"Node required")
    def test_checks_require_stylesheet_and_script_tags(self):
        examples=[
            ('<link rel="stylesheet" href="styles.css">', '<link rel="preload" href="styles.css" as="style">', "styles.css"),
            ('<link rel="stylesheet" href="styles.css">', '<img src="styles.css">', "styles.css"),
            ('<script defer src="app.js"></script>', '<img src="app.js">', "app.js"),
        ]
        for original,replacement,asset in examples:
            with self.subTest(replacement=replacement):
                site=dict(self.site)
                site["about.html"]=site["about.html"].replace(original,replacement)
                problems=n.targets.web_checks(site)
                expected={"styles.css":"Missing stylesheet link", "app.js":"Missing script tag"}[asset]
                self.assertTrue(any("about.html" in error and expected in error and asset in error
                                    for error in problems),problems)

    @unittest.skipUnless(n.shutil.which("node"),"Node required")
    def test_checks_accept_case_insensitive_stylesheet_relation(self):
        self.site["index.html"]=self.site["index.html"].replace('rel="stylesheet"','rel="StyleSheet"')
        self.assertEqual(n.targets.web_checks(self.site),[])

    def test_preview_is_inert(self):
        import base64,re
        self.site["index.html"]=self.site["index.html"].replace("<main>",'<main><script>foo()</script><img src="https://invalid/">')
        doc=n.targets.preview(self.site,"index.html")
        self.assertIn('sandbox=""',doc)
        inner=base64.b64decode(re.search('base64,([^"]+)',doc)[1]).decode()
        self.assertNotIn("<script",inner)
        self.assertNotIn("<img",inner)
        self.assertIn("default-src 'none'",inner)

    def test_web_export_rejects_edits(self):
        j=n.new("test",kind="Website",sound=False)
        j.update(phase=3,assets=self.site)
        n.process(j)
        z=zipfile.ZipFile(io.BytesIO(n.export(j)))
        self.assertIsNone(z.testzip())
        self.assertIn('about.html',z.namelist())
        j['assets']['styles.css']+=' '
        with self.assertRaises(ValueError): n.export(j)

if __name__=="__main__": unittest.main()
