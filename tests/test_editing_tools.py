"""Field masks and level routing for the in-place editing tools.

The Google Ads client is a MagicMock: get_type() hands back a blank object the
manager fills in, and copy_from() records the FieldMask it was given. That is
enough to check the one thing that breaks silently against the real API, which
is the set of mask paths each edit sends.
"""

from unittest.mock import MagicMock

import pytest

from managers.ad_group_manager import AdGroupManager
from managers.ad_manager import AdManager
from managers.campaign_manager import BiddingStrategyType, CampaignManager
from managers.extensions_manager import ExtensionsManager, SitelinkConfig
from managers.keyword_manager import KeywordManager


def _client():
    client = MagicMock()
    client.copy_from = MagicMock(
        side_effect=lambda dest, mask: setattr(dest, "paths", list(mask.paths))
    )
    return client


def _mask(client):
    (_dest, mask), _ = client.copy_from.call_args
    return list(mask.paths)


# --------------------------------------------------------------------------- ads


def test_update_ad_masks_only_passed_fields_and_builds_text_assets():
    client = _client()
    AdManager(client).update_ad(
        "123",
        "456",
        {
            "final_urls": ["https://x.test"],
            "path1": "shoes",
            "headlines": ["Plain", {"text": "Pinned", "pinned_field": "headline_1"}],
        },
    )

    assert _mask(client) == [
        "final_urls",
        "responsive_search_ad.path1",
        "responsive_search_ad.headlines",
    ]
    client.get_service("AdService").mutate_ads.assert_called_once()
    # one AdTextAsset per headline, and the pin resolved through the enum
    text_asset_calls = [
        c for c in client.get_type.call_args_list if c.args == ("AdTextAsset",)
    ]
    assert len(text_asset_calls) == 2
    client.enums.ServedAssetFieldTypeEnum.__getitem__.assert_called_once_with(
        "HEADLINE_1"
    )


def test_update_ad_clears_with_empty_string():
    client = _client()
    AdManager(client).update_ad(
        "123", "456", {"final_url_suffix": "", "tracking_url_template": ""}
    )
    assert _mask(client) == ["final_url_suffix", "tracking_url_template"]


# --------------------------------------------------------------------------- ad groups


def test_update_ad_group_masks_url_fields():
    client = _client()
    AdGroupManager(client).update_ad_group(
        "123", "789", {"final_url_suffix": "a=b", "tracking_url_template": "{lpurl}"}
    )
    assert _mask(client) == ["final_url_suffix", "tracking_url_template"]


def test_update_ad_group_sets_target_cpa_override():
    client = _client()
    AdGroupManager(client).update_ad_group("123", "789", {"target_cpa_micros": 8_000_000_000})
    assert _mask(client) == ["target_cpa_micros"]
    assert client.get_type("AdGroupOperation").update.target_cpa_micros == 8_000_000_000


def test_update_ad_group_clears_target_cpa_override():
    # None = clear: the path goes in the mask with the field left unset, so the ad
    # group falls back to the campaign's target.
    client = _client()
    AdGroupManager(client).update_ad_group("123", "789", {"target_cpa_micros": None})
    assert _mask(client) == ["target_cpa_micros"]
    assert "target_cpa_micros" not in vars(client.get_type("AdGroupOperation").update)


# --------------------------------------------------------------------------- extensions


def test_sitelink_links_to_ad_group_when_ad_group_id_given():
    client = _client()
    ExtensionsManager(client).add_sitelink_extension(
        "123", None, [SitelinkConfig("Shop", "https://x.test")], ad_group_id="789"
    )
    client.get_service(
        "AdGroupAssetService"
    ).mutate_ad_group_assets.assert_called_once()
    client.get_service(
        "CampaignAssetService"
    ).mutate_campaign_assets.assert_not_called()


def test_sitelink_links_to_campaign_by_default():
    client = _client()
    ExtensionsManager(client).add_sitelink_extension(
        "123", "555", [SitelinkConfig("Shop", "https://x.test")]
    )
    client.get_service(
        "CampaignAssetService"
    ).mutate_campaign_assets.assert_called_once()
    client.get_service("AdGroupAssetService").mutate_ad_group_assets.assert_not_called()


def test_sitelink_refuses_both_or_neither_target_before_creating_assets():
    client = _client()
    manager = ExtensionsManager(client)
    with pytest.raises(ValueError):
        manager.add_sitelink_extension(
            "123", "555", [SitelinkConfig("Shop", "https://x.test")], ad_group_id="789"
        )
    with pytest.raises(ValueError):
        manager.add_structured_snippet("123", None, "Types", ["a", "b", "c"])
    client.get_service("AssetService").mutate_assets.assert_not_called()


def test_update_sitelink_masks_only_passed_fields():
    client = _client()
    ExtensionsManager(client).update_sitelink(
        "123", "42", link_text="New", description2=""
    )
    assert _mask(client) == ["sitelink_asset.link_text", "sitelink_asset.description2"]


# --------------------------------------------------------------------------- campaign bidding


@pytest.mark.parametrize(
    ("strategy", "kwargs", "expected"),
    [
        (
            BiddingStrategyType.MAXIMIZE_CONVERSIONS,
            {"target_cpa_micros": 25_000_000},
            ["maximize_conversions.target_cpa_micros"],
        ),
        (
            BiddingStrategyType.MAXIMIZE_CONVERSIONS,
            {},
            ["maximize_conversions.target_cpa_micros"],
        ),
        (BiddingStrategyType.MANUAL_CPC, {}, ["manual_cpc.enhanced_cpc_enabled"]),
        (
            BiddingStrategyType.TARGET_ROAS,
            {"target_roas": 4.0, "cpc_bid_ceiling_micros": 2_000_000},
            ["target_roas.target_roas", "target_roas.cpc_bid_ceiling_micros"],
        ),
        (
            BiddingStrategyType.TARGET_SPEND,
            {"cpc_bid_ceiling_micros": 1_000_000},
            ["target_spend.cpc_bid_ceiling_micros"],
        ),
    ],
)
def test_update_campaign_bidding_always_writes_a_leaf_path(strategy, kwargs, expected):
    client = _client()
    result = CampaignManager(client).update_campaign_bidding(
        "123", "555", strategy, **kwargs
    )
    assert _mask(client) == expected
    assert result["updated_fields"] == expected


def test_update_campaign_bidding_rejects_target_strategies_without_a_target():
    client = _client()
    with pytest.raises(ValueError):
        CampaignManager(client).update_campaign_bidding(
            "123", "555", BiddingStrategyType.TARGET_CPA
        )
    with pytest.raises(ValueError):
        CampaignManager(client).update_campaign_bidding(
            "123", "555", BiddingStrategyType.TARGET_IMPRESSION_SHARE
        )


# --------------------------------------------------------------------------- negative keywords


def _criterion_row(level, criterion_id, negative=True, type_name="KEYWORD"):
    row = MagicMock()
    crit = getattr(row, f"{level}_criterion")
    crit.criterion_id = int(criterion_id)
    crit.negative = negative
    crit.type_.name = type_name
    return row


def test_remove_negative_keywords_routes_by_level():
    client = _client()
    client.get_service("GoogleAdsService").search.return_value = [
        _criterion_row("campaign", 1),
        _criterion_row("campaign", 2),
    ]
    client.get_service(
        "CampaignCriterionService"
    ).mutate_campaign_criteria.return_value.results = [1, 2]

    result = KeywordManager(client).remove_negative_keywords(
        "123", ["1", "2"], campaign_id="555"
    )

    assert result == {
        "negative_keywords_removed": 2,
        "level": "campaign",
        "message": "Successfully removed 2 negative keywords",
    }
    client.get_service(
        "AdGroupCriterionService"
    ).mutate_ad_group_criteria.assert_not_called()


def test_remove_negative_keywords_refuses_if_any_id_is_not_a_negative_keyword():
    client = _client()
    client.get_service("GoogleAdsService").search.return_value = [
        _criterion_row("ad_group", 1),
        _criterion_row("ad_group", 2, negative=False),
    ]
    with pytest.raises(ValueError, match="Nothing was removed"):
        KeywordManager(client).remove_negative_keywords(
            "123", ["1", "2", "3"], ad_group_id="789"
        )
    client.get_service(
        "AdGroupCriterionService"
    ).mutate_ad_group_criteria.assert_not_called()


def test_remove_negative_keywords_needs_exactly_one_level():
    with pytest.raises(ValueError):
        KeywordManager(_client()).remove_negative_keywords("123", ["1"])
    with pytest.raises(ValueError):
        KeywordManager(_client()).remove_negative_keywords(
            "123", ["1"], ad_group_id="1", campaign_id="2"
        )
