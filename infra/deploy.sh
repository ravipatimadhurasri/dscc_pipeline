#!/usr/bin/env bash
# Run in Bash with Azure CLI signed into the integration subscription.
# This script provisions the existing Iris environment in France Central.
# The budget, GitHub reviewer and deployment identity are managed by the owner.
set -euo pipefail
: "${ALERT_EMAIL:?Set ALERT_EMAIL to the approved action-group recipient}"
here=$(cd "$(dirname "$0")" && pwd)
group=rg-projet-iris
az group create -n "$group" -l francecentral --tags projet=dscc equipe=iris -o none
for template in iris-foundation iris-container-app iris-function-app; do
  az deployment group create -g "$group" -n "$template" --template-file "$here/$template.json" -o none
done
az deployment group create -g "$group" -n iris-monitoring --template-file "$here/monitoring.json" --parameters email="$ALERT_EMAIL" -o none
storage=$(az deployment group show -g "$group" -n iris-foundation --query properties.outputs.storageAccount.value -o tsv)
app=$(az deployment group show -g "$group" -n iris-function-app --query properties.outputs.appName.value -o tsv)
principal=$(az functionapp identity show -g "$group" -n "$app" --query principalId -o tsv)
scope=$(az storage account show -g "$group" -n "$storage" --query id -o tsv)
for role in 'Storage Blob Data Contributor' 'Storage Queue Data Contributor' 'Storage Table Data Contributor'; do
  az role assignment create --role "$role" --scope "$scope" --assignee-object-id "$principal" --assignee-principal-type ServicePrincipal -o none
done
# Upload only the public web assets. Other storage containers stay private.
az storage blob service-properties update --account-name "$storage" --static-website --index-document index.html -o none
origin=$(az storage account show -g "$group" -n "$storage" --query primaryEndpoints.web -o tsv)
az functionapp cors add -g "$group" -n "$app" --allowed-origins "${origin%/}" -o none
az storage blob upload --account-name "$storage" -c '$web' -n dashboard.js -f "$here/../web/dashboard.js" --content-type application/javascript --overwrite -o none
az storage blob upload --account-name "$storage" -c '$web' -n index.html -f "$here/../web/index.html" --content-type text/html --overwrite -o none
# Register the event route after the dispatcher is indexed.
project=$(mktemp -d)
(cd "$here/../functions" && zip -q "$project/functions.zip" function_app.py host.json requirements.txt)
az functionapp deployment source config-zip -g "$group" -n "$app" --src "$project/functions.zip" --build-remote true
site=$(az functionapp show -g "$group" -n "$app" --query id -o tsv)
az eventgrid event-subscription create --source-resource-id "$scope" -n iris-input-created --endpoint-type azurefunction --endpoint "$site/functions/dispatcher" --included-event-types Microsoft.Storage.BlobCreated --subject-begins-with /blobServices/default/containers/input/blobs/ -o none
