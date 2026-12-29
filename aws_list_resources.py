#!/usr/bin/env python3

import argparse
import boto3
import botocore.config
import botocore.exceptions
import concurrent.futures
import datetime
import fnmatch
import importlib.metadata
import json
import os
import packaging.requirements
import packaging.version
import pathlib
import re
import sys

AWS_DEFAULT_REGION = "us-east-1"

BOTO_CLIENT_CONFIG = botocore.config.Config(
    connect_timeout=5,
    read_timeout=20,
    retries={"total_max_attempts": 10, "mode": "standard"},
    user_agent_appid="aws-list-resources",
)

TIMESTAMP_FORMAT = "%Y%m%d%H%M%S"


def apply_default_resources_filter(resource_type, resources):
    """
    Filters out default resources that are always present in an AWS account, independent of whether the respective
    AWS service is actually used or not. Returns the list of remaining resources after applying the filter.
    """
    match resource_type:
        case "AWS::Billing::BillingView":
            return {k: v for k, v in resources.items() if ":billingview/primary" not in k}

        case "AWS::AppConfig::DeploymentStrategy":
            return {k: v for k, v in resources.items() if not k.startswith("AppConfig.")}

        case "AWS::AppConfig::Extension":
            return {k: v for k, v in resources.items() if "::extension/AWS." not in v.get("Arn", "")}

        case "AWS::AppRunner::AutoScalingConfiguration":
            return {k: v for k, v in resources.items() if ":autoscalingconfiguration/DefaultConfiguration/" not in k}

        case "AWS::AppRunner::ObservabilityConfiguration":
            return {k: v for k, v in resources.items() if ":observabilityconfiguration/DefaultConfiguration/" not in k}

        case "AWS::Athena::DataCatalog":
            return {k: v for k, v in resources.items() if k != "AwsDataCatalog"}

        case "AWS::Athena::WorkGroup":
            return {k: v for k, v in resources.items() if k != "primary"}

        case "AWS::Backup::BackupVault":
            return {k: v for k, v in resources.items() if k != "Default"}

        case "AWS::BCM::Dashboard":
            return {k: v for k, v in resources.items() if ":dashboard/managed-" not in k}

        case "AWS::Bedrock::IntelligentPromptRouter":
            return {k: v for k, v in resources.items() if ":default-prompt-router/" not in k}

        case "AWS::BedrockMantle::Project":
            return {k: v for k, v in resources.items() if ":project/default" not in k}

        case "AWS::Cassandra::Keyspace":
            return {k: v for k, v in resources.items() if k != "system_multiregion_info"}

        case "AWS::CloudFormation::PublicTypeVersion":
            return {k: v for k, v in resources.items() if "::type/" not in k}

        case "AWS::CloudFront::CachePolicy":
            default_resources = (
                "08627262-05a9-4f76-9ded-b50ca2e3a84f",
                "17322e93-4707-445a-93bc-6c8c16621822",
                "1b1c9610-973a-4fb9-9932-a6c274840887",
                "1c6db51a-a33f-469a-8245-dae26771f530",
                "2e54312d-136d-493c-8eb9-b001f22f67d2",
                "4135ea2d-6df8-44a3-9df3-4b5a84be39ad",
                "4c02794c-7c81-4ba1-8b5d-e05fb0f95ed8",
                "4cc15a8a-d715-48a4-82b8-cc0b614638fe",
                "4d1d2f1d-3a71-49ad-9e08-7ea5d843a556",
                "658327ea-f89d-4fab-a63d-7e88639e58f6",
                "766eb028-1aff-4eb2-a5a4-2674e1538f26",
                "7e5fad67-ee98-4ad0-b05a-394999eefc1a",
                "83da9c7e-98b4-4e11-a168-04f0df8e2c65",
                "a6bad946-36c3-4c33-aa98-362c74a7fb13",
                "b2884449-e4de-46a7-ac36-70bc7f1ddd6d",
            )
            return {k: v for k, v in resources.items() if k not in default_resources}

        case "AWS::CloudFront::OriginRequestPolicy":
            default_resources = (
                "216adef6-5c7f-47e4-b989-5492eafa07d3",
                "33f36d7e-f396-46d9-90e0-52428a34d9dc",
                "59781a5b-3903-41f3-afcb-af62929ccde1",
                "775133bc-15f2-49f9-abea-afb2e0bf67d2",
                "88a5eaf4-2fd4-4709-b370-b4c650ea3fcf",
                "acba4595-bd28-49b8-b9fe-13317c0390fa",
                "b689b0a8-53d0-40ab-baf2-68738e2966ac",
                "bf0718e1-ba1e-49d1-88b1-f726733018ae",
            )
            return {k: v for k, v in resources.items() if k not in default_resources}

        case "AWS::CloudFront::ResponseHeadersPolicy":
            default_resources = (
                "5cc3b908-e619-4b99-88e5-2cf7f45965bd",
                "60669652-455b-4ae9-85a4-c4c02393f86c",
                "67f7725c-6f97-4210-82d7-5512b31e9d03",
                "e61eb60c-9c35-4d20-a928-2b84e02af89c",
                "eaab4381-ed33-4a86-88ca-d9558dc6cd63",
            )
            return {k: v for k, v in resources.items() if k not in default_resources}

        case "AWS::CloudTrail::Dashboard":
            return {k: v for k, v in resources.items() if v.get("Type") != "MANAGED"}

        case "AWS::CodeDeploy::DeploymentConfig":
            return {k: v for k, v in resources.items() if not k.startswith("CodeDeployDefault.")}

        case "AWS::CodePipeline::CustomActionType":
            default_resources = (
                "Approval|Manual|1",
                "Build|CodeBuild|1",
                "Build|ECRBuildAndPublish|1",
                "Compute|Commands|1",
                "Deploy|AlexaSkillsKit|1",
                "Deploy|AppConfig|1",
                "Deploy|CloudFormationStackInstances|1",
                "Deploy|CloudFormationStackSet|1",
                "Deploy|CloudFormation|1",
                "Deploy|CodeDeployToECS|1",
                "Deploy|CodeDeploy|1",
                "Deploy|EC2|1",
                "Deploy|ECS|1",
                "Deploy|EKS|1",
                "Deploy|Lambda|1",
                "Deploy|ElasticBeanstalk|1",
                "Deploy|OpsWorks|1",
                "Deploy|S3|1",
                "Deploy|S3PublishDev|1",
                "Deploy|ServiceCatalog|1",
                "Invoke|CodePipeline|1",
                "Invoke|InspectorScan|1",
                "Invoke|Lambda|1",
                "Invoke|Snyk|1",
                "Invoke|StepFunctions|1",
                "Source|CodeCommit|1",
                "Source|CodeStarSourceConnection|1",
                "Source|ECR|1",
                "Source|GitHub|1",
                "Source|S3|1",
                "Test|CodeBuild|1",
                "Test|DeviceFarm|1",
                "Test|GhostInspector|1",
                "Test|MFStormRunner|1",
                "Test|Runscope|1",
            )
            return {k: v for k, v in resources.items() if k not in default_resources}

        case "AWS::DAX::ParameterGroup":
            return {k: v for k, v in resources.items() if not k.startswith("default.dax")}

        case "AWS::DocDB::DBClusterParameterGroup":
            return {k: v for k, v in resources.items() if not k.startswith("default.")}

        case "AWS::EC2::PrefixList":
            return {k: v for k, v in resources.items() if v.get("OwnerId") != "AWS"}

        case "AWS::ECS::CapacityProvider":
            default_resources = ("FARGATE", "FARGATE_SPOT")
            return {k: v for k, v in resources.items() if k not in default_resources}

        case "AWS::ElastiCache::ParameterGroup":
            return {k: v for k, v in resources.items() if not k.startswith("default.")}

        case "AWS::ElastiCache::User":
            return {k: v for k, v in resources.items() if not k.startswith("default")}

        case "AWS::ElastiCache::UserGroup":
            return {k: v for k, v in resources.items() if not k.startswith("default")}

        case "AWS::Events::EventBus":
            return {k: v for k, v in resources.items() if k != "default"}

        case "AWS::GameLift::Location":
            default_resources = (
                "af-south-1",
                "af-south-1-los-1",
                "ap-east-1",
                "ap-northeast-1",
                "ap-northeast-2",
                "ap-northeast-3",
                "ap-south-1",
                "ap-south-2",
                "ap-southeast-1",
                "ap-southeast-2",
                "ap-southeast-3",
                "ap-southeast-5",
                "ap-southeast-7",
                "ca-central-1",
                "eu-central-1",
                "eu-north-1",
                "eu-south-1",
                "eu-south-2",
                "eu-west-1",
                "eu-west-2",
                "eu-west-3",
                "il-central-1",
                "me-south-1",
                "mx-central-1",
                "sa-east-1",
                "us-east-1",
                "us-east-1-atl-1",
                "us-east-1-atl-2",
                "us-east-1-bue-1",
                "us-east-1-chi-1",
                "us-east-1-chi-2",
                "us-east-1-dfw-1",
                "us-east-1-dfw-2",
                "us-east-1-iah-1",
                "us-east-1-iah-2",
                "us-east-1-lim-1",
                "us-east-1-mci-1",
                "us-east-1-mia-2",
                "us-east-1-nyc-2",
                "us-east-2",
                "us-west-1",
                "us-west-2",
                "us-west-2-den-1",
                "us-west-2-lax-1",
                "us-west-2-phx-1",
                "us-west-2-phx-2",
            )
            return {k: v for k, v in resources.items() if k not in default_resources}

        case "AWS::Glue::ConnectionType":
            return {}

        case "AWS::IAM::ManagedPolicy":
            return {k: v for k, v in resources.items() if not k.startswith("arn:aws:iam::aws:policy/")}

        case "AWS::IoT::DomainConfiguration":
            default_resources = ("iot:CredentialProvider", "iot:Data-ATS", "iot:Jobs")
            return {k: v for k, v in resources.items() if k not in default_resources}

        case "AWS::IoT::EncryptionConfiguration":
            return {k: v for k, v in resources.items() if k != account_id}

        case "AWS::IoTManagedIntegrations::CloudConnector":
            default_resources = (
                "/0ceb310c61db4014acf6c4b0b7a97008",
                "/45bbf9e301dc44bda90affc9ca823893",
                "/9365fccb574542008002c6e16a2661c1",
                "/bad4fce562694454ad06bb72cb224704",
            )
            return {
                k: v for k, v in resources.items() if not any([k.endswith(suffix) for suffix in default_resources])
            }

        case "AWS::KMS::Alias":
            return {k: v for k, v in resources.items() if not k.startswith("alias/aws/")}

        case "AWS::MediaLive::CloudWatchAlarmTemplate":
            return {k: v for k, v in resources.items() if "::cloudwatch-alarm-template:aws-" not in v.get("Arn", "")}

        case "AWS::MediaConvert::Queue":
            return {k: v for k, v in resources.items() if k != "Default"}

        case "AWS::MediaLive::CloudWatchAlarmTemplateGroup":
            return {
                k: v for k, v in resources.items() if "::cloudwatch-alarm-template-group:aws-" not in v.get("Arn", "")
            }

        case "AWS::MemoryDB::ACL":
            return {k: v for k, v in resources.items() if k != "open-access"}

        case "AWS::MemoryDB::ParameterGroup":
            return {k: v for k, v in resources.items() if not k.startswith("default.")}

        case "AWS::MemoryDB::User":
            return {k: v for k, v in resources.items() if k != "default"}

        case "AWS::Neptune::DBClusterParameterGroup":
            return {k: v for k, v in resources.items() if not k.startswith("default.")}

        case "AWS::Neptune::DBParameterGroup":
            return {k: v for k, v in resources.items() if not k.startswith("default.")}

        case "AWS::RAM::Permission":
            return {k: v for k, v in resources.items() if v.get("PermissionType") != "AWS_MANAGED"}

        case "AWS::RDS::DBClusterParameterGroup":
            return {k: v for k, v in resources.items() if not k.startswith("default.")}

        case "AWS::RDS::DBParameterGroup":
            return {k: v for k, v in resources.items() if not k.startswith("default.")}

        case "AWS::RDS::OptionGroup":
            return {k: v for k, v in resources.items() if not k.startswith("default:")}

        case "AWS::RedshiftServerless::ExpressConfiguration":
            return {k: v for k, v in resources.items() if k != "express-default"}

        case "AWS::Route53Resolver::FirewallDomainList":
            return {k: v for k, v in resources.items() if not v.get("CreatorRequestId", "").startswith("AWSManaged")}

        case "AWS::Route53Resolver::ResolverRule":
            return {k: v for k, v in resources.items() if not k.startswith("rslvr-autodefined-")}

        case "AWS::Route53Resolver::ResolverRuleAssociation":
            return {k: v for k, v in resources.items() if not k.startswith("rslvr-autodefined-")}

        case "AWS::S3::BucketPolicy":
            return {k: v for k, v in resources.items() if v.get("PolicyDocument")}

        case "AWS::S3::StorageLens":
            return {k: v for k, v in resources.items() if k != "default-account-dashboard"}

        case "AWS::SecurityAgent::SecurityRequirementPack":
            default_resources = (
                "srp-am-base",
                "srp-am-nist-csf",
                "srp-am-pci-dss",
                "srp-am-well-architected",
            )
            return {k: v for k, v in resources.items() if k not in default_resources}

        case "AWS::SMSVOICE::OptOutList":
            return {k: v for k, v in resources.items() if k != "Default"}

        case "AWS::SMSVOICE::ResourcePolicy":
            return {k: v for k, v in resources.items() if ":opt-out-list/Default" not in k}

        case "AWS::SSM::Document":
            default_prefixes = (
                "AWS",
                "AlertLogic",
                "Amazon",
                "Aws",
                "CrowdStrike",
                "Dynatrace",
                "FalconSensor",
                "New-Relic",
                "SSM",
                "TrendMicro",
            )
            return {
                k: v for k, v in resources.items() if not any([k.startswith(prefix) for prefix in default_prefixes])
            }

        case "AWS::SSM::PatchBaseline":
            return {k: v for k, v in resources.items() if not v.get("Name", "").startswith("AWS-")}

        case "AWS::Scheduler::ScheduleGroup":
            return {k: v for k, v in resources.items() if k != "default"}

        case "AWS::XRay::Group":
            return {k: v for k, v in resources.items() if ":group/Default" not in k}

        case "AWS::XRay::SamplingRule":
            return {k: v for k, v in resources.items() if ":sampling-rule/Default" not in k}

        case _:
            return resources


def get_supported_resource_types(cloudformation_client, filter_prefix):
    """
    Returns the set of resource types that are supported in a region, as reported by the CloudFormation registry.
    Examples: AWS::EC2::RouteTable, AWS::IAM::Role, AWS::KMS::Key, etc. The given prefix can be used to filter the
    resource types returned.
    """
    resource_types = set()
    list_types_paginator = cloudformation_client.get_paginator("list_types")
    list_types_filters = {"Category": "AWS_TYPES"}
    if filter_prefix:
        list_types_filters["TypeNamePrefix"] = filter_prefix

    for provisioning_type in ("FULLY_MUTABLE", "IMMUTABLE"):
        for list_types_page in list_types_paginator.paginate(
            Type="RESOURCE",
            Visibility="PUBLIC",
            ProvisioningType=provisioning_type,
            DeprecatedStatus="LIVE",
            Filters=list_types_filters,
        ):
            for type in list_types_page["TypeSummaries"]:
                resource_types.add(type["TypeName"])

    return resource_types


def get_resources(cloudcontrol_client, resource_type):
    """
    Returns a dict of discovered resources of the given resource type, retrieved via the Cloud Control API. In case
    listing fails due to known common Cloud Control API exceptions, an empty dict is returned.
    """
    collected_resources = {}
    list_resources_paginator = cloudcontrol_client.get_paginator("list_resources")
    try:
        for list_resources_page in list_resources_paginator.paginate(TypeName=resource_type):
            resources_in_page = apply_default_resources_filter(
                resource_type,
                {
                    item["Identifier"]: json.loads(item.get("Properties", "{}"))
                    for item in list_resources_page["ResourceDescriptions"]
                },
            )

            # The Cloud Control "List" operation already returns resource properties. Depending on the resource
            # type, more information can be available via the "Get" operation. We try to fetch this information
            # here, but stick with the already available result of the "List" operation on any kind of error.
            if args.store_details:
                for resource_identifier in resources_in_page:
                    try:
                        get_resource_response = cloudcontrol_client.get_resource(
                            TypeName=resource_type, Identifier=resource_identifier
                        )
                        resource_properties = json.loads(
                            get_resource_response["ResourceDescription"].get("Properties", "{}")
                        )
                        if resource_properties:
                            resources_in_page[resource_identifier] = resource_properties

                    except Exception:
                        pass

            collected_resources.update(resources_in_page)

    # Ignore known exceptions of the Cloud Control API that can occur when the "List" operation is not
    # supported for a resource type or when the "List" operation requires additional parameters.
    except (
        cloudcontrol_client.exceptions.from_code("HandlerInternalFailureException"),
        cloudcontrol_client.exceptions.from_code("GeneralServiceException"),
        cloudcontrol_client.exceptions.from_code("TypeNotFoundException"),
        cloudcontrol_client.exceptions.from_code("InvalidRequestException"),
        cloudcontrol_client.exceptions.from_code("ResourceNotFoundException"),
        cloudcontrol_client.exceptions.from_code("UnsupportedActionException"),
        cloudcontrol_client.exceptions.from_code("ServiceInternalErrorException"),
        cloudcontrol_client.exceptions.from_code("HandlerFailureException"),
        cloudcontrol_client.exceptions.from_code("AlreadyExistsException"),
    ):
        pass

    return collected_resources


def get_common_string_prefix(str_values):
    """
    Returns the common prefix of the given strings. If there is no common prefix, an empty string is returned.
    """
    if not str_values:
        return ""
    shortest_str = min(str_values, key=len)
    for pos, char in enumerate(shortest_str):
        if any(s[pos] != char for s in str_values):
            return shortest_str[0:pos]
    return shortest_str


def get_normalized_resource_type_content(value):
    """
    Returns a copy of the given resource type content with all lists sorted, including nested ones. This allows for
    comparisons that are independent of list order.
    """
    if isinstance(value, dict):
        return {k: get_normalized_resource_type_content(v) for k, v in value.items()}
    if isinstance(value, list):
        normalized_items = [get_normalized_resource_type_content(item) for item in value]
        return sorted(normalized_items, key=lambda item: json.dumps(item, sort_keys=True))
    return value


def get_repeated_resource_types():
    """
    Returns the resource types that are reported with the same content by all targeted regions (e.g., global
    resources). The order of list elements is ignored, as it can differ across regions. If only one region is targeted,
    an empty list is returned.
    """
    if len(args.regions) < 2:
        return []

    repeated_resource_types = []
    for resource_type in result_collection["regions"][args.regions[0]]:
        resource_type_content = get_normalized_resource_type_content(
            result_collection["regions"][args.regions[0]][resource_type]
        )
        is_repeated = True
        for region in args.regions[1:]:
            comparison_resource_type_content = get_normalized_resource_type_content(
                result_collection["regions"][region].get(resource_type)
            )
            if resource_type_content != comparison_resource_type_content:
                is_repeated = False
                break
        if is_repeated:
            repeated_resource_types.append(resource_type)

    return repeated_resource_types


def log_error(msg, region):
    """
    Logs the given error message to both the result file and to console output.
    """
    result_collection["_metadata"]["errors"][region].append(msg)
    print("Error: {}".format(msg))


def analyze_region(region):
    """
    Reads resource types that are supported in the given region, lists their respective resources (if not filtered
    by arguments) and adds them to the result collection.
    """
    boto_session = boto3.Session(profile_name=args.profile, region_name=region)

    print("Reading supported resource types for region {}".format(region))
    cloudformation_client = boto_session.client("cloudformation", config=BOTO_CLIENT_CONFIG)

    # If there are resource type arguments, we can try to make the listing of supported resource types more efficient
    # by limiting the listing to a common prefix. All prefix characters until the first wildcard character supported
    # by fnmatch are considered: *, ?, [
    resource_types_in_arguments = set(args.include_resource_types + args.exclude_resource_types)
    resource_types_prefixes = [re.split(r"[*?[]", val)[0] for val in resource_types_in_arguments]
    resource_types_common_prefix = get_common_string_prefix(resource_types_prefixes)
    try:
        resource_types_supported = get_supported_resource_types(cloudformation_client, resource_types_common_prefix)
    except Exception as ex:
        msg = "Unable to list supported resource types for region {}: {}".format(region, ex)
        log_error(msg, region)
        return

    # Log if there are resource type arguments that don't have any matches in this region
    for pattern in sorted(resource_types_in_arguments):
        if not fnmatch.filter(resource_types_supported, pattern):
            msg = "Provided resource type does not match any supported resource types in region {}: {}".format(
                region, pattern
            )
            log_error(msg, region)

    # Filter resource types by include and exclude arguments
    resource_types_targeted = set()
    for pattern in args.include_resource_types:
        resource_types_targeted.update(fnmatch.filter(resource_types_supported, pattern))
    for pattern in args.exclude_resource_types:
        resource_types_targeted.difference_update(fnmatch.filter(resource_types_supported, pattern))
    resource_types_targeted = sorted(resource_types_targeted)

    # Log if no resource types remain to be listed after applying include and exclude arguments
    if not resource_types_targeted:
        msg = "No resource types to be listed for region: {}".format(region)
        log_error(msg, region)
        return

    # List resources for each targeted resource type
    cloudcontrol_client = boto_session.client("cloudcontrol", config=BOTO_CLIENT_CONFIG)
    for resource_type in resource_types_targeted:
        print("Listing {}, region {}".format(resource_type, region))
        try:
            resources = get_resources(cloudcontrol_client, resource_type)
            if resources:
                result_collection["regions"][region][resource_type] = resources

        except Exception as ex:
            msg = "Unable to list resource type in region {}: {}: {}".format(region, resource_type, ex)
            log_error(msg, region)


def parse_resource_types(val):
    """
    Parses resource type arguments.
    """
    if not val:
        return []
    resource_types = [item.strip() for item in val.split(",")]
    if not all(resource_types):
        raise argparse.ArgumentTypeError("Invalid resource type specification")
    return resource_types


def parse_regions(val):
    """
    Parses region argument.
    """
    if val.strip() == "ALL":
        return "ALL"
    regions = [item.strip() for item in val.split(",")]
    if not all(regions) or "ALL" in regions:
        raise argparse.ArgumentTypeError("Invalid region specification")
    return sorted(set(regions))


if __name__ == "__main__":
    # Check runtime environment
    if sys.version_info < (3, 11):
        print("Python version 3.11 or higher required")
        sys.exit(1)
    with open(os.path.join(pathlib.Path(__file__).parent, "requirements.txt"), "r") as requirements_file:
        for requirements_line in requirements_file.read().splitlines():
            requirement = packaging.requirements.Requirement(requirements_line)
            expected_version_specifier = requirement.specifier
            try:
                installed_version = packaging.version.parse(importlib.metadata.version(requirement.name))
                if installed_version not in expected_version_specifier:
                    raise ImportError()
            except Exception:
                print("Unfulfilled requirement: {}".format(requirements_line))
                sys.exit(1)

    # Parse arguments
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("-h", "--help", action="help", help="Show this help message and exit.")
    parser.add_argument(
        "--exclude-resource-types",
        default="",
        type=parse_resource_types,
        help="Do not list the specified comma-separated resource types (supports wildcards).",
    )
    parser.add_argument(
        "--include-resource-types",
        default="*",
        type=parse_resource_types,
        help="Only list the specified comma-separated resource types (supports wildcards).",
    )
    parser.add_argument(
        "--profile",
        help="Named AWS profile to use when running the command.",
    )
    parser.add_argument(
        "--regions",
        required=True,
        type=parse_regions,
        help="Comma-separated list of target AWS regions or 'ALL'.",
    )
    parser.add_argument(
        "--store-details",
        action="store_true",
        help="Fetch a more detailed resource configuration description for each discovered resource.",
    )
    args = parser.parse_args()

    # Use the default region configured by the user and use a fallback value if none is set
    try:
        boto_session = boto3.Session(profile_name=args.profile)
        if not boto_session.region_name:
            boto_session = boto3.Session(profile_name=args.profile, region_name=AWS_DEFAULT_REGION)
    except botocore.exceptions.BotoCoreError as ex:
        print("Error: {}".format(ex))
        sys.exit(1)

    # Test for valid credentials
    try:
        sts_client = boto_session.client("sts", config=BOTO_CLIENT_CONFIG)
        get_caller_identity_response = sts_client.get_caller_identity()
    except (botocore.exceptions.BotoCoreError, botocore.exceptions.ClientError) as ex:
        print("Unable to validate AWS credentials for partition 'aws': {}".format(ex))
        sys.exit(1)
    else:
        account_id = get_caller_identity_response["Account"]
        account_principal = get_caller_identity_response["Arn"]

    # Validate partition
    partition = account_principal.split(":")[1]
    if partition != "aws":
        print("Invalid AWS partition '{}': only 'aws' is supported".format(partition))
        sys.exit(1)

    # Prepare target regions
    ec2_client = boto_session.client("ec2", config=BOTO_CLIENT_CONFIG)
    try:
        ec2_response = ec2_client.describe_regions(AllRegions=False)
        enabled_regions = [region["RegionName"] for region in ec2_response["Regions"]]
    except Exception as ex:
        print("Unable to list regions enabled in the account: {}".format(ex))
        sys.exit(1)
    if args.regions == "ALL":
        args.regions = sorted(enabled_regions)
    else:
        for region in args.regions:
            if region not in enabled_regions:
                print("Invalid or disabled region for account: {}".format(region))
                sys.exit(1)

    # Prepare results directory
    results_directory = os.path.join(os.path.relpath(os.path.dirname(__file__) or "."), "results")
    try:
        os.mkdir(results_directory)
    except FileExistsError:
        pass
    except PermissionError:
        print("Unable to create results directory: permission denied")
        sys.exit(1)

    # Prepare result collection structure
    run_timestamp = datetime.datetime.now(datetime.timezone.utc).strftime(TIMESTAMP_FORMAT)
    result_collection = {
        "_metadata": {
            "account_id": account_id,
            "account_principal": account_principal,
            "errors": {region: [] for region in args.regions},
            "invocation": " ".join(sys.argv),
            "run_timestamp": run_timestamp,
        },
        "regions": {
            "_multiple": {},
            **{region: {} for region in args.regions},
        },
    }

    # Collect resources using one thread per target region
    print("Analyzing account ID {}".format(account_id))
    futures = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(args.regions)) as executor:
        for region in args.regions:
            future = executor.submit(analyze_region, region)
            futures[future] = region
        for future in concurrent.futures.as_completed(futures.keys()):
            try:
                future.result()
            except Exception as ex:
                region = futures[future]
                msg = "Unexpected error while collecting resources for region {}: {}".format(region, ex)
                log_error(msg, region)

    # Move resources that are reported by all regions with the same content (e.g., global resources) to the
    # "_multiple" section of the result collection
    for resource_type in get_repeated_resource_types():
        for region in args.regions:
            resource_content = result_collection["regions"][region].pop(resource_type)
        result_collection["regions"]["_multiple"][resource_type] = resource_content

    # Write result file
    result_file = os.path.join(results_directory, "resources_{}_{}.json".format(account_id, run_timestamp))
    with open(result_file, "w", encoding="utf-8") as out_file:
        json.dump(result_collection, out_file, indent=2, sort_keys=True)

    print("\nDone, result file written to {}".format(result_file))
