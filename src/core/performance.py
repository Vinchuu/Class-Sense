"""Keep inference and display work bounded on classroom PCs."""
import os
import onnxruntime as ort


def limits(cpus, force=False):
    available = max(1,(cpus or 1)-1)
    light = force or available < 4
    return light,min(2 if light else 8,available)


LIGHT,THREADS = limits(getattr(os,"process_cpu_count",os.cpu_count)(),os.getenv("CLASSSENSE_LIGHT")=="1")


def session_options(auxiliary=False):
    options = ort.SessionOptions()
    options.intra_op_num_threads = min(THREADS,1 if LIGHT else 2) if auxiliary else THREADS
    options.inter_op_num_threads = 1
    options.add_session_config_entry("session.intra_op.allow_spinning","0")
    options.log_severity_level = 3
    return options
