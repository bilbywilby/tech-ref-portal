import json
from pathlib import Path
import pytest
from pydantic import ValidationError
from portal.schemas import PortalConfigModel


@pytest.mark.unit
def test_portal_config_valid_parsing(sample_portal_config_dict: dict) -> None:
    model = PortalConfigModel.model_validate(sample_portal_config_dict)
    assert model.portal_id == "trp-core-01"
    assert model.debug is False
    assert "architecture" in model.tags
    assert model.metadata["environment"] == "production"


@pytest.mark.unit
def test_portal_config_serialization(sample_portal_config_dict: dict) -> None:
    model = PortalConfigModel.model_validate(sample_portal_config_dict)
    dumped_dict = model.model_dump()
    assert dumped_dict["portal_id"] == "trp-core-01"
    dumped_json = model.model_dump_json(exclude_unset=True)
    assert "trp-core-01" in dumped_json


@pytest.mark.unit
def test_portal_config_validation_failures(invalid_portal_config_dict: dict) -> None:
    with pytest.raises(ValidationError) as exc_info:
        PortalConfigModel.model_validate(invalid_portal_config_dict)
    error_fields = {err["loc"][0] for err in exc_info.value.errors()}
    assert {"portal_id", "version", "debug"}.issubset(error_fields)


@pytest.mark.unit
def test_file_payload_loading(temp_payload_file: Path) -> None:
    data_dict = json.loads(temp_payload_file.read_text(encoding="utf-8"))
    model = PortalConfigModel.model_validate(data_dict)
    assert model.portal_id == "trp-core-01"
