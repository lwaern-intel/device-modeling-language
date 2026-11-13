# © 2026 Intel Corporation
# SPDX-License-Identifier: MPL-2.0

import os
import unittest
from pathlib import Path

from dml import dmlc
from dml.env import is_windows

class TestDmlc(unittest.TestCase):
    # Corresponds to invoking DMLC with
    #
    # --simics-api=7
    # --breaking-change=all
    # -I${SIMICS_BASE_DIR}/${HOST_TYPE}/bin/dml/include
    # -I${SIMICS_BASE_DIR}/{HOST_TYPE}/bin/dml
    # -I${SIMICS_BASE_DIR}/${HOST_TYPE}/bin/dml/api/7
    # dmlc_test.dml dmlc-test
    def test_minimal_device_compiles(self):
        simics_base = Path(os.environ['SIMICS_BASE'])
        host_type = 'win64' if is_windows() else 'linux64'
        dml_dir = simics_base / host_type / 'bin' / 'dml'
        input_file = Path(__file__).parent / 'dmlc_test.dml'
        args = ['--simics-api=7', '--breaking-change=all',
                f'-I{dml_dir / "include"}',
                f'-I{dml_dir}',
                f'-I{dml_dir / "api" / "7"}',
                str(input_file), 'dmlc-test']
        self.assertEqual(dmlc.main(args), 0)

if __name__ == '__main__':
    unittest.main()
