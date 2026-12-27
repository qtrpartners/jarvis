mock_provider "google" {}
variables {
  project_id               = "jarvis-test"
  region                   = "us-central1"
  environment              = "stage"
  service_account          = "worker@jarvis-test.iam.gserviceaccount.com"
  executor_service_account = "notebook@jarvis-test.iam.gserviceaccount.com"
  network                  = "private"
  subnetwork               = "private-jobs"
  images = {
    core = "us-central1-docker.pkg.dev/jarvis-test/research/core@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    gpu  = "us-central1-docker.pkg.dev/jarvis-test/research/gpu@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
  }
  runtime_environment = {
    RP_ANALYSIS_CONFIG = "{}"
    RP_STORAGE_URI     = "gs://owned-test-artifacts"
    RP_RESOURCE_CONFIG = "{\"managed\":true,\"state\":{\"plugin\":\"postgresql\"}}"
  }
}
run "native_profiles" {
  command = plan
  assert {
    condition     = google_cloud_run_v2_job.profile["gpu-gpu-l4"].labels["resource_class"] == "gpu-l4" && google_cloud_run_v2_job.profile["core-medium"].labels["cost_owner"] == "research"
    error_message = "Native definitions must retain resource and default billing attribution."
  }
  assert {
    condition     = length(google_cloud_run_v2_job.profile) == 4
    error_message = "CPU profiles need all classes; GPU gets its explicit class."
  }
  assert {
    condition     = google_cloud_run_v2_job.profile["gpu-gpu-l4"].template[0].template[0].containers[0].resources[0].limits["nvidia.com/gpu"] == "1" && google_cloud_run_v2_job.profile["gpu-gpu-l4"].template[0].template[0].node_selector[0].accelerator == "nvidia-l4"
    error_message = "GPU must select one actual NVIDIA L4."
  }
  assert {
    condition     = google_cloud_run_v2_job.profile["gpu-gpu-l4"].template[0].template[0].timeout == "930s" && google_cloud_run_v2_job.profile["gpu-gpu-l4"].template[0].template[0].max_retries == 0
    error_message = "Native GPU work must be bounded with no implicit retry charges."
  }
  assert {
    condition     = google_cloud_run_v2_job.profile["core-medium"].name == "research-core" && google_cloud_run_v2_job.profile["core-large-memory"].template[0].template[0].containers[0].resources[0].limits["memory"] == "32Gi"
    error_message = "Named targets must agree with CLI selection and native high-memory sizing."
  }
}
run "reject_mutable_image" {
  command = plan
  variables { images = { core = "image:latest" } }
  expect_failures = [var.images]
}
run "reject_private_ledger_omission" {
  command = plan
  variables {
    runtime_environment = { RP_ANALYSIS_CONFIG = "{}", RP_STORAGE_URI = "gs://owned", RP_RESOURCE_CONFIG = "{\"state\":{\"plugin\":\"sqlite\"}}" }
  }
  expect_failures = [var.runtime_environment]
}
