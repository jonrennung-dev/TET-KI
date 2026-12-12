from unittest.mock import patch

import start_tet


def test_version_flag_prints_product_version():
    with patch("builtins.print") as mock_print:
        result = start_tet.main(["--version"])

    assert result == 0
    mock_print.assert_called_once_with("TET 1.0.0")
