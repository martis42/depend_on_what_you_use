#include "tests/workspace/consumer.h"
#include "tests/workspace/other/private_dep.h"
#include "tests/workspace/private_dep.h"

int consumer() {
    return missing_dep() + missing_custom_dep() + private_dep() + other_private_dep();
}
