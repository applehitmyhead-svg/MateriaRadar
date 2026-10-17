<#
MateriaRadar-only outbound firewall policy.
Default Plan is read-only. Apply requires an administrator and explicit confirmation.
Rollback removes only rule names recorded by this script; no host-wide defaults change.
Win32 loopback bypasses these firewall rules on the verified host; use the application
network guard as well. Rule existence alone is not proof of loopback isolation.
#>
[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'High')]
param(
    [ValidateSet('Plan', 'Apply', 'Rollback')][string]$Mode = 'Plan',
    [string]$ProgramRoot = (Join-Path $env:LOCALAPPDATA 'Programs\Feedstock'),
    [string]$StatePath = (Join-Path $env:LOCALAPPDATA 'Feedstock\Security\egress-state.json')
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$group = 'MateriaRadar Public Web Only v1'
$prefix = 'MateriaRadar.Egress.v1.'
$blockedAddresses = @(
    'LocalSubnet', '0.0.0.0/8', '10.0.0.0/8', '100.64.0.0/10', '127.0.0.0/8',
    '169.254.0.0/16', '172.16.0.0/12', '192.0.0.0/24', '192.0.2.0/24',
    '192.88.99.0/24', '192.168.0.0/16', '198.18.0.0/15', '198.51.100.0/24',
    '203.0.113.0/24', '224.0.0.0/3', '::/96', '::ffff:0:0/96',
    '64:ff9b::/96', '64:ff9b:1::/48', '100::/64', '2001::/23',
    '2001:db8::/32', '2002::/16', '3fff::/20', 'fc00::/7', 'fe80::/10', 'ff00::/8'
)

function Test-Administrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
function Save-State($value) {
    $folder = Split-Path -Parent $StatePath
    [void][IO.Directory]::CreateDirectory($folder)
    $json = $value | ConvertTo-Json -Depth 8
    [IO.File]::WriteAllText($StatePath, $json, [Text.UTF8Encoding]::new($false))
}
function Remove-OwnedRules($names) {
    foreach ($name in $names) {
        if ($name -notmatch '^MateriaRadar\.Egress\.v1\.[0-9a-f]{32}\.[0-9]+\.[A-Za-z0-9]+$') {
            throw 'The rollback state contains an unexpected rule name.'
        }
        $rule = Get-NetFirewallRule -PolicyStore PersistentStore -Name $name -ErrorAction SilentlyContinue
        if ($null -ne $rule) {
            if ($rule.Group -ne $group) { throw 'Rule group ownership mismatch.' }
            $rule | Remove-NetFirewallRule -Confirm:$false -ErrorAction Stop
        }
    }
}

if ($Mode -eq 'Rollback') {
    if (-not (Test-Administrator)) { throw 'Run an administrator PowerShell for rollback.' }
    $state = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
    if ($state.schema -ne 1 -or $state.group -ne $group -or
        $state.id -notmatch '^[0-9a-f]{32}$') { throw 'Invalid rollback state.' }
    $names = @($state.rule_names)
    foreach ($name in $names) {
        if (-not $name.StartsWith("$prefix$($state.id).", [StringComparison]::Ordinal)) {
            throw 'The rollback state refers to a different installation.'
        }
    }
    if ($PSCmdlet.ShouldProcess("$($names.Count) recorded MateriaRadar rules", 'Rollback')) {
        Remove-OwnedRules $names
        $state.status = 'rolled_back'
        Save-State $state
    }
    return
}

$resolvedRoot = (Resolve-Path -LiteralPath $ProgramRoot -ErrorAction Stop).ProviderPath
$programs = @('Feedstock.exe', 'feedstock-cli.exe' | ForEach-Object {
    $file = Get-Item -LiteralPath (Join-Path $resolvedRoot $_) -ErrorAction Stop
    if ($file.PSIsContainer -or $file.Extension -ine '.exe') { throw 'Expected a frozen executable.' }
    $file.FullName
})
$profiles = @(Get-NetFirewallProfile -PolicyStore ActiveStore |
    Select-Object Name, Enabled, DefaultOutboundAction, DefaultInboundAction)
$existing = @(Get-NetFirewallRule -PolicyStore PersistentStore -ErrorAction Stop |
    Where-Object Group -eq $group)
$dnsStatus = (Get-Service -Name Dnscache -ErrorAction Stop).Status.ToString()
$plan = [ordered]@{
    mode = $Mode
    programs = $programs
    profiles = $profiles
    dns_client_service = $dnsStatus
    existing_owned_rules = $existing.Count
    total_rules = 258 * $programs.Count
    rules_per_program = [ordered]@{
        deny_nonpublic_or_local_subnet = 1
        deny_tcp_ports_except_80_443 = 1
        deny_each_non_tcp_ip_protocol = 255
        allow_tcp_80_443 = 1
    }
    blocked_remote_addresses = $blockedAddresses
    blocked_tcp_ports = @('0-79', '81-442', '444-65535')
    allowed_transport = 'Non-loopback traffic: TCP 80/443 only; nonpublic destinations blocked'
    loopback_block_guaranteed = $false
    loopback_isolation = 'Requires the application network guard; verify using an owned loopback target'
    state_path = $StatePath
    host_default_policy_changed = $false
    applied = $false
}
if ($Mode -eq 'Plan') {
    $plan | ConvertTo-Json -Depth 8
    return
}
if (-not (Test-Administrator)) { throw 'Run an administrator PowerShell to apply this policy.' }
if (@($profiles | Where-Object { -not $_.Enabled }).Count) {
    throw 'Every active firewall profile must be enabled. This script will not change host defaults.'
}
if ($dnsStatus -ne 'Running') { throw 'The Windows DNS Client service must be running.' }
if ($existing.Count) { throw 'An existing MateriaRadar policy must be rolled back first.' }
if (Test-Path -LiteralPath $StatePath) {
    $previous = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
    if ($previous.status -notin @('rolled_back', 'rolled_back_after_failure')) {
        throw 'An existing rollback record must be reviewed before applying another policy.'
    }
}
if (-not $PSCmdlet.ShouldProcess(($programs -join ', '),
        "Apply $($plan.total_rules) program-specific outbound rules")) { return }

$id = [Guid]::NewGuid().ToString('N')
$created = [Collections.Generic.List[string]]::new()
$state = [ordered]@{
    schema = 1
    id = $id
    group = $group
    created_utc = [DateTime]::UtcNow.ToString('o')
    programs = $programs
    profiles_before = $profiles
    status = 'applying'
    rule_names = @()
}
# Write the rollback identity before any rule is created.
Save-State $state
try {
    for ($index = 0; $index -lt $programs.Count; $index++) {
        $program = $programs[$index]
        $base = "$prefix$id.$index."
        $definitions = @(
            @{ Name = $base + 'Private'; Action = 'Block'; Protocol = 'Any';
               RemoteAddress = $blockedAddresses },
            @{ Name = $base + 'OtherTCP'; Action = 'Block'; Protocol = 'TCP';
               RemotePort = @('0-79', '81-442', '444-65535') }
        )
        foreach ($protocol in 0..255) {
            if ($protocol -ne 6) {
                $definitions += @{ Name = $base + "Protocol$protocol"; Action = 'Block';
                                   Protocol = "$protocol" }
            }
        }
        # Allow comes last; no broad allow rule is added. A failure rolls back the
        # recorded rules. Host defaults and Win32 loopback exceptions remain in force.
        $definitions += @{ Name = $base + 'Web'; Action = 'Allow'; Protocol = 'TCP';
                           RemotePort = @('80', '443') }
        foreach ($definition in $definitions) {
            $name = $definition.Name
            $state.rule_names = @($created.ToArray()) + $name
            Save-State $state
            $parameters = @{
                PolicyStore = 'PersistentStore'; Group = $group; Program = $program
                Direction = 'Outbound'; Profile = 'Any'; Enabled = 'True'
                DisplayName = $name; ErrorAction = 'Stop'
            }
            New-NetFirewallRule @parameters @definition | Out-Null
            $created.Add($name)
        }
    }
    $state.status = 'applied'
    $state.rule_names = @($created.ToArray())
    Save-State $state
    [ordered]@{ applied = $true; created_rules = $created.Count; state_path = $StatePath } |
        ConvertTo-Json
}
catch {
    $failure = $_
    # Only the script's recorded names are touched, including a rule whose creation
    # succeeded just before an interruption/exception.
    Remove-OwnedRules @($state.rule_names)
    $state.status = 'rolled_back_after_failure'
    Save-State $state
    throw $failure
}
