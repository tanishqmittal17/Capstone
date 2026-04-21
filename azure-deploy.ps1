<#
Azure deployment script for the Retail Management project (customized for Tanishq Mittal)

USAGE:
  - Edit the variables below (especially passwords and unique names) before running.
  - Run this from PowerShell in the repo root where `docker-compose.yml` lives.
  - Requires Azure CLI installed and `az login` already performed.
#>

## Configuration - EDIT THESE
$ResourceGroup = "tanishq-mittal-rg"
$Location = "centralindia"
$ACRName = "tanishqmittalacr"          # must be globally unique and lowercase
$PlanName = "tanishq-plan"
$WebAppName = "tanishq-retail-app"
$BackendImage = "retail_management_backend:latest"
$FrontendImage = "retail_management_frontend:latest"
$PostgresServer = "tanishqpgserver"    # must be globally unique
$PostgresAdmin = "pgadmin"
$PostgresPassword = "<ReplaceWithStrongPassword!>"  # REPLACE
$DBName = "intelliretail"

Write-Host "[1/14] Creating resource group..."
az group create --name $ResourceGroup --location $Location | Out-Null

Write-Host "[2/14] Creating ACR (this may take a minute)..."
az acr create --resource-group $ResourceGroup --name $ACRName --sku Basic --admin-enabled true | Out-Null

Write-Host "[3/14] Building and pushing backend image to ACR using Azure build..."
az acr build --registry $ACRName -t $BackendImage -f intelliretail/Dockerfile intelliretail

Write-Host "[4/14] Building and pushing frontend image to ACR using Azure build..."
az acr build --registry $ACRName -t $FrontendImage -f intelliretail/streamlit_app/Dockerfile intelliretail/streamlit_app

Write-Host "[5/14] Verifying ACR repositories..."
az acr repository list -n $ACRName --output table

Write-Host "[6/14] Backing up docker-compose.yml to docker-compose.yml.bak"
if (Test-Path docker-compose.yml) { Copy-Item docker-compose.yml docker-compose.yml.bak -Force }

Write-Host "[7/14] Updating docker-compose.yml to reference images in ACR (backup created)"
if (Test-Path docker-compose.yml) {
    $compose = Get-Content docker-compose.yml -Raw
    # Replace backend build with image line (best-effort). Review the file after running.
    $compose = $compose -replace "(?ms)backend:\s*\n\s*build:.*?\n","backend:\n    image: $($ACRName).azurecr.io/$($BackendImage)\n"
    $compose = $compose -replace "(?ms)frontend:\s*\n\s*build:.*?\n","frontend:\n    image: $($ACRName).azurecr.io/$($FrontendImage)\n"
    Set-Content -Path docker-compose.yml -Value $compose
} else {
    Write-Warning "docker-compose.yml not found in current folder. Please update it manually to use ACR images." 
}

Write-Host "[8/14] Creating App Service plan..."
az appservice plan create -g $ResourceGroup -n $PlanName --sku B1 --is-linux | Out-Null

Write-Host "[9/14] Creating Web App with multi-container compose (uploads local docker-compose.yml)..."
az webapp create -g $ResourceGroup -p $PlanName -n $WebAppName --multicontainer-config-type compose --multicontainer-config-file docker-compose.yml

Write-Host "[10/14] Configure ACR credentials for the Web App (using admin credentials)..."
$acrCreds = az acr credential show --name $ACRName -o json | ConvertFrom-Json
$acrUser = $acrCreds.username
$acrPass = $acrCreds.passwords[0].value
az webapp config container set --name $WebAppName --resource-group $ResourceGroup --docker-registry-server-url https://$($ACRName).azurecr.io --docker-registry-server-user $acrUser --docker-registry-server-password $acrPass

Write-Host "[11/14] Provisioning Azure Database for PostgreSQL (Flexible Server)"
az postgres flexible-server create -g $ResourceGroup -n $PostgresServer -l $Location --admin-user $PostgresAdmin --admin-password $PostgresPassword --sku-name Standard_B1ms
az postgres flexible-server db create --resource-group $ResourceGroup --server-name $PostgresServer --database-name $DBName

Write-Host "[12/14] Set DATABASE_URL and basic app settings on the webapp"
$dbHost = "$($PostgresServer).postgres.database.azure.com"
$DATABASE_URL = "postgresql+asyncpg://$($PostgresAdmin):$($PostgresPassword)@$($dbHost):5432/$($DBName)"
az webapp config appsettings set -g $ResourceGroup -n $WebAppName --settings DATABASE_URL="$DATABASE_URL" GROQ_API_KEY="" APP_ENV="production" DEBUG="false"

Write-Host "[13/14] Restarting webapp to pick up new images and settings"
az webapp restart -g $ResourceGroup -n $WebAppName

Write-Host "[14/14] Tail logs (press Ctrl+C to stop)"
az webapp log tail -g $ResourceGroup -n $WebAppName

Write-Host "Deployment script finished. Review docker-compose.yml and Azure portal for any post-deploy config (firewall rules for Postgres, managed identity, secrets)."

Write-Host "Notes:"
Write-Host " - Replace <ReplaceWithStrongPassword!> in this script before running."
Write-Host " - For production, disable ACR admin user and use Managed Identity + 'AcrPull' role assignment instead of passing ACR credentials."
Write-Host " - If App Service cannot reach Postgres, add firewall rules or configure private endpoint / VNet integration."
