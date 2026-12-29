/* SPDX-License-Identifier: LGPL-2.1-or-later */
#pragma once
/* Only the active decoder may notify its owning input synchronously. */
struct plane_failure {
    void (*report)(void *);
    void *input;
};
#define PLANE_FAILURE_VAR "gst-plane-consumer-failure"
