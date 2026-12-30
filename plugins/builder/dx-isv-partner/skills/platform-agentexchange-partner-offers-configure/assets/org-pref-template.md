# TransactableMarketplacePrivateOfferSettings XML Template

Use this exact structure for the settings metadata file. `scripts/partner-offers-pref.sh` writes it for you; this page documents what it produces. In direct mode the same file is written into a temporary project that is deleted afterwards.

## File path (project mode)

```text
<packageDir>/main/default/settings/TransactableMarketplacePrivateOffer.settings-meta.xml
```

## Template

```xml
<?xml version="1.0" encoding="UTF-8"?>
<TransactableMarketplacePrivateOfferSettings xmlns="http://soap.sforce.com/2006/04/metadata">
    <enableTransactableMarketplaceReceivePartnerOffers>true</enableTransactableMarketplaceReceivePartnerOffers>
</TransactableMarketplacePrivateOfferSettings>
```

Replace `true` with `false` to disable.

## Notes

- The XML root is `TransactableMarketplacePrivateOfferSettings`, available from API version 67.0+. On the CLI it is addressed as the settings member `Settings:TransactableMarketplacePrivateOffer`, never by the `…Settings` type name.
- This type is registered with `apiCreateAllowed="false"` and `apiDeleteAllowed="false"` — it can only be updated, not created or deleted via the API. This does NOT mean you should skip writing the file: the preference always exists in the org with a default value, so writing a new local settings file and deploying it is treated as an update by the Metadata API and is always valid.
- The `xmlns` attribute is required; omitting it causes a deploy parse error.
- The field name is `enableTransactableMarketplaceReceivePartnerOffers` (note the `enable` prefix).
