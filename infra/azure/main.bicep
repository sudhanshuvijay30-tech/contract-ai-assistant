@description('Azure region for the Container Apps environment and Log Analytics workspace.')
param location string = resourceGroup().location

@description('Short globally unique environment name prefix.')
param namePrefix string = 'contract-ai'

@description('Published API container image. Use a pinned tag or digest, not latest.')
param apiImage string

@description('Published React frontend container image. Use a pinned tag or digest, not latest.')
param webImage string

@secure()
@description('Shared API bearer token. Supply a long random value from a secret manager.')
param apiAuthToken string

@secure()
@description('PostgreSQL SQLAlchemy URL, including credentials and TLS settings.')
param databaseUrl string

@secure()
@description('Redis URL for RQ, including TLS and authentication where required.')
param redisUrl string

@secure()
@description('OpenAI key. Leave empty only when the selected model provider does not need it.')
param openAiApiKey string

@description('Existing Azure Storage account that hosts the classic Azure Files share used for app data.')
param storageAccountName string

@description('Existing Azure Files share name. The share must already exist.')
param storageShareName string

@secure()
@description('Storage account key used by the Container Apps Azure Files mount.')
param storageAccountKey string

@description('Model provider used by the backend.')
@allowed([
  'openai'
])
param llmProvider string = 'openai'

@description('Optional registry hostname; leave blank for publicly pullable images.')
param registryServer string = ''

@description('Registry username when using a private container registry.')
param registryUsername string = ''

@secure()
@description('Registry password or token when using a private container registry.')
param registryPassword string = ''

var suffix = uniqueString(resourceGroup().id)
var environmentName = '${namePrefix}-env-${suffix}'
var workspaceName = '${namePrefix}-logs-${suffix}'
var apiName = '${namePrefix}-api-${suffix}'
var webName = '${namePrefix}-web-${suffix}'
var workerName = '${namePrefix}-worker-${suffix}'
var logsApiVersion = '2020-08-01'

resource logs 'Microsoft.OperationalInsights/workspaces@2022-10-01' = {
  name: workspaceName
  location: location
  properties: {
    retentionInDays: 30
    sku: {
      name: 'PerGB2018'
    }
  }
}

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: environmentName
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: listKeys(logs.id, logsApiVersion).primarySharedKey
      }
    }
  }
}

resource contractData 'Microsoft.App/managedEnvironments/storages@2023-11-02-preview' = {
  parent: environment
  name: 'contract-data'
  properties: {
    azureFile: {
      accountName: storageAccountName
      accountKey: storageAccountKey
      shareName: storageShareName
      accessMode: 'ReadWrite'
    }
  }
}

var registrySecret = empty(registryServer) ? [] : [
  {
    name: 'registry-password'
    value: registryPassword
  }
]
var registryConfiguration = empty(registryServer) ? [] : [
  {
    server: registryServer
    username: registryUsername
    passwordSecretRef: 'registry-password'
  }
]

resource web 'Microsoft.App/containerApps@2025-07-01' = {
  name: webName
  location: location
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Single'
      secrets: registrySecret
      registries: registryConfiguration
      ingress: {
        external: true
        targetPort: 80
        transport: 'http'
        allowInsecure: false
      }
    }
    template: {
      containers: [
        {
          name: 'web'
          image: webImage
          resources: {
            cpu: 0.25
            memory: '0.5Gi'
          }
        }
      ]
      scale: {
        minReplicas: 1
        maxReplicas: 3
      }
    }
  }
}

resource api 'Microsoft.App/containerApps@2025-07-01' = {
  name: apiName
  location: location
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Single'
      secrets: concat(registrySecret, [
        { name: 'api-token', value: apiAuthToken }
        { name: 'database-url', value: databaseUrl }
        { name: 'redis-url', value: redisUrl }
        { name: 'openai-api-key', value: openAiApiKey }
      ])
      registries: registryConfiguration
      ingress: {
        external: true
        targetPort: 8000
        transport: 'http'
        allowInsecure: false
      }
    }
    template: {
      containers: [
        {
          name: 'api'
          image: apiImage
          env: [
            { name: 'ENVIRONMENT', value: 'production' }
            { name: 'AUTH_ENABLED', value: 'true' }
            { name: 'API_AUTH_TOKEN', secretRef: 'api-token' }
            { name: 'STORAGE_BACKEND', value: 'postgres' }
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'DATABASE_AUTO_CREATE', value: 'false' }
            { name: 'JOB_BACKEND', value: 'rq' }
            { name: 'REDIS_URL', secretRef: 'redis-url' }
            { name: 'LLM_PROVIDER', value: llmProvider }
            { name: 'OPENAI_API_KEY', secretRef: 'openai-api-key' }
            { name: 'EMBEDDING_PROVIDER', value: 'local' }
            { name: 'ALLOWED_ORIGINS', value: 'https://${web.properties.configuration.ingress.fqdn}' }
            { name: 'CHROMA_PERSIST_DIRECTORY', value: '/app/data/chroma' }
            { name: 'CONTRACTS_DIRECTORY', value: '/app/data/contracts' }
            { name: 'UPLOADS_DIRECTORY', value: '/app/data/uploads' }
          ]
          resources: {
            cpu: 1
            memory: '2Gi'
          }
          volumeMounts: [
            { volumeName: 'contract-data', mountPath: '/app/data' }
          ]
        }
      ]
      scale: {
        minReplicas: 1
        maxReplicas: 1
      }
      volumes: [
        {
          name: 'contract-data'
          storageType: 'AzureFile'
          storageName: contractData.name
          mountOptions: 'dir_mode=0770,file_mode=0660,uid=100,gid=101'
        }
      ]
    }
  }
}

resource worker 'Microsoft.App/containerApps@2025-07-01' = {
  name: workerName
  location: location
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Single'
      secrets: concat(registrySecret, [
        { name: 'api-token', value: apiAuthToken }
        { name: 'database-url', value: databaseUrl }
        { name: 'redis-url', value: redisUrl }
        { name: 'openai-api-key', value: openAiApiKey }
      ])
      registries: registryConfiguration
    }
    template: {
      containers: [
        {
          name: 'worker'
          image: apiImage
          command: ['/bin/sh', '-c']
          args: ['rq worker contract-ai-assistant --url "$REDIS_URL"']
          env: [
            { name: 'ENVIRONMENT', value: 'production' }
            { name: 'AUTH_ENABLED', value: 'true' }
            { name: 'API_AUTH_TOKEN', secretRef: 'api-token' }
            { name: 'STORAGE_BACKEND', value: 'postgres' }
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'DATABASE_AUTO_CREATE', value: 'false' }
            { name: 'JOB_BACKEND', value: 'rq' }
            { name: 'REDIS_URL', secretRef: 'redis-url' }
            { name: 'LLM_PROVIDER', value: llmProvider }
            { name: 'OPENAI_API_KEY', secretRef: 'openai-api-key' }
            { name: 'EMBEDDING_PROVIDER', value: 'local' }
            { name: 'CHROMA_PERSIST_DIRECTORY', value: '/app/data/chroma' }
            { name: 'CONTRACTS_DIRECTORY', value: '/app/data/contracts' }
            { name: 'UPLOADS_DIRECTORY', value: '/app/data/uploads' }
          ]
          resources: {
            cpu: 0.5
            memory: '1Gi'
          }
          volumeMounts: [
            { volumeName: 'contract-data', mountPath: '/app/data' }
          ]
        }
      ]
      scale: {
        minReplicas: 1
        maxReplicas: 1
      }
      volumes: [
        {
          name: 'contract-data'
          storageType: 'AzureFile'
          storageName: contractData.name
          mountOptions: 'dir_mode=0770,file_mode=0660,uid=100,gid=101'
        }
      ]
    }
  }
}

output apiUrl string = 'https://${api.properties.configuration.ingress.fqdn}'
output webUrl string = 'https://${web.properties.configuration.ingress.fqdn}'
output logAnalyticsWorkspace string = logs.name
