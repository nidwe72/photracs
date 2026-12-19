"""The workspace locator of the helpers (separation phase S4c0): the tests
find the snapshot from any working directory."""
import os
import unittest
from unittest import mock

import helpers


class WorkspaceTest(unittest.TestCase):

    def test_walks_up_to_the_folder_holding_cyrodracs_db(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('CYRODRACS_WORKSPACE', None)
            ws = helpers.find_workspace()
        self.assertTrue(os.path.isdir(os.path.join(ws, 'cyrodracs_db')))
        self.assertTrue(helpers.HERE.startswith(ws + os.sep))
        self.assertTrue(os.path.isfile(helpers.SNAPSHOT), helpers.SNAPSHOT)

    def test_environment_variable_wins(self):
        with mock.patch.dict(os.environ, {'CYRODRACS_WORKSPACE': '/some/where/else'}):
            self.assertEqual('/some/where/else', helpers.find_workspace())


if __name__ == '__main__':
    unittest.main()
