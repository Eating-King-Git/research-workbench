import contextlib
import io
import json
from unittest.mock import patch

import test_check_library
import catalog
import check_library
import space
import workbench


class PortableLibraryTests(test_check_library.LibraryArchiveTests):
    """Repeat archive invariants against the shipped portable space layout."""

    def refresh(self):
        space.put(self.site / space.MARKER, {'schema_version': 1})
        for name in ('topics.json', 'process.json', 'documents.json'):
            if not (self.site / name).exists():
                space.put(self.site / name, {'schema_version': 1, 'topics': []})
        self.app.state.catalog.ensure(force=True)
        space.sync(self.site)

    def test_offline_catalog_uses_deployed_configuration(self):
        # The portable runtime owns its configuration; no embedded legacy app
        # or legacy snapshot is required inside the user's data directory.
        custom = self.fixture.base / 'custom-program'
        (custom / 'data').mkdir(parents=True)
        space.put(custom / 'data/directions.json', [{'id': 'mine', 'name': 'My direction'}])
        with patch.object(catalog, 'BASE', custom):
            self.app = test_check_library.create_app(self.site, test_mode=True)
            self.client = test_check_library.TestClient(self.app)
            self.addCleanup(self.client.close)
            self.refresh()
            self.assertEqual(self.verify()['status'], 'structural-pass')
            legacy = self.site / check_library.SNAPSHOT
            legacy.write_text('invalid legacy snapshot', encoding='utf-8')
            self.assertEqual(self.verify()['status'], 'structural-pass')
            current = self.site / space.REQUIRED[-1]
            snap = json.loads(current.read_text(encoding='utf-8').split('=', 1)[1].strip().removesuffix(';'))
            self.assertEqual(snap['directions'], ['My direction'])
            snap['directions'] = ['Wrong direction']
            space.put(current, 'window.WORKBENCH_SNAPSHOT=' + json.dumps(snap) + ';')
            self.assertTrue(any('分类方向' in error for error in self.verify()['errors']))

    def test_unknown_space_version_is_rejected(self):
        space.put(self.site / space.MARKER, {'schema_version': 99})
        with self.assertRaises(ValueError):
            self.verify()

    def test_check_library_uses_bound_space_and_running_port(self):
        space.put(self.site / '07_个人记录/.runtime/endpoint.json', {'port': 19877})
        with patch.object(space, 'config', return_value={'site': str(self.site), 'port': 19876}), \
                patch.object(check_library, 'run', return_value=0) as checker:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(workbench.main(['check-library', '--capture-baseline']), 0)
            args = checker.call_args.args[0]
            self.assertEqual(args[args.index('--site') + 1], str(self.site.resolve()))
            self.assertEqual(args[args.index('--base-url') + 1], 'http://127.0.0.1:19877')
            self.assertIn('--capture-baseline', args)

    def test_missing_portable_snapshot_does_not_fall_back_to_legacy(self):
        (self.site / space.REQUIRED[-1]).unlink()
        with self.assertRaises(FileNotFoundError):
            self.verify()
