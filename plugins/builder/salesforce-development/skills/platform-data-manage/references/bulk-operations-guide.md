<!-- Parent: platform-data-manage/SKILL.md -->
# Bulk Operations Guide

When and how to use Salesforce Bulk API operations.

## Decision Matrix

| Record Count | Recommended API | Command |
|--------------|-----------------|---------|
| 1-10 | Single Record | `sf data create record` |
| 11-2000 | Standard API | `sf data query` + Apex |
| 2000-10M | Bulk API 2.0 | `sf data import bulk` |
| 10M+ | Data Loader | External tool |

## Bulk API 2.0 Commands

### Import (Insert)
```bash
sf data import bulk \
  --file accounts.csv \
  --sobject Account \
  --target-org myorg \
  --wait 30
```

### Update
```bash
sf data update bulk \
  --file updates.csv \
  --sobject Account \
  --target-org myorg \
  --wait 30
```

### Upsert (Insert or Update)
```bash
sf data upsert bulk \
  --file upsert.csv \
  --sobject Account \
  --external-id External_Id__c \
  --target-org myorg \
  --wait 30
```

### Delete
```bash
sf data delete bulk \
  --file delete.csv \
  --sobject Account \
  --target-org myorg \
  --wait 30
```

### Export
```bash
sf data export bulk \
  --query "SELECT Id, Name FROM Account" \
  --output-file accounts.csv \
  --target-org myorg \
  --wait 30
```

## CSV Format Requirements

- First row: Field API names
- UTF-8 encoding
- Comma delimiter (default)
- Max 100MB per file

## Relating Child Records to a Parent

A child row points at its parent by Id, or by a key Salesforce can match on: an External ID field, or a standard field whose describe shows `idLookup: true`. `Account.Name` is neither, so it can't head a column. List the keys of an object:

```bash
sf sobject describe --sobject Account --target-org myorg --json \
  | jq -r '.result.fields[] | select(.externalId or .idLookup) | .name'
```

### With parent Ids

The Contact, Opportunity and custom object templates in `assets/csv/` work this way.

1. Import the parents from `account-import.csv`.
2. Read the Ids they were given:

   ```bash
   sf data query \
     --query "SELECT Id, Name FROM Account WHERE Name LIKE 'Test Import Account%'" \
     --target-org myorg \
     --result-format csv
   ```

3. Replace each `<Id of ...>` in the child file with the matching Id, then import the child file.

### With an External ID

Better for loads you repeat, or when the same rows go to several orgs: record Ids differ in each org, the external key doesn't. Fill the External ID field on the parent, then head the child column `Account.External_Id__c` (`Account__r.External_Id__c` for a custom lookup). See `assets/bulk/bulk-upsert-external-id.apex`.

## Bulk API Limits

| Limit | Value |
|-------|-------|
| Batches per 24 hours | 15,000, shared by Bulk API and Bulk API 2.0 |
| Records per 24 hours | 150,000,000 |
| Max file size | 100 MB |
| Max concurrent jobs | 100 |

## Error Handling

```bash
# Job still running: wait for it, on the machine that started it
# (update, upsert and delete each have their own resume command)
sf data import resume --job-id [job-id]

# Job finished: write the successful and failed rows to CSV files
sf data bulk results --job-id [job-id] --target-org myorg
```

## Best Practices

1. **Chunk large files** - Split files >100MB
2. **Use --wait** - Monitor completion
3. **Handle partial failures** - Check result files
4. **Test in sandbox** - Validate before production
